# Developing Tavan

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## How it fits the stack

The development stack includes a persona picker. With [external Core](docs/external-core.md), Tavan uses real OIDC, organizations, quotas, consent, approvals and messages. Other applications reach Tavan through registered Core tools, product events and authorized API integrations, including the optional Sohbat coding handoff.

```mermaid
flowchart LR
  C["Candidate"] --> PLAYER["tavan-player<br/>exam player, offline queue, IDE"]
  C --> WEB["tavan-web<br/>catalogue, dashboards, /b/&lt;badge&gt;"]
  E["Employer / reviewer"] --> WEB
  V["Anyone with a badge link"] --> WEB
  ATS["Any ATS (API key, webhooks)"] --> API
  WEB --> API["tavan-api<br/>REST /v1 · MCP /mcp · badges · scheduler"]
  PLAYER -->|"allow-listed BFF, attempt token in httpOnly cookie"| API
  API --> PG[("PostgreSQL<br/>tavan_api · tavan_grader, RLS")]
  API --> RD[("Valkey<br/>run queue, limits")]
  RD --> SBX["tavan-sandbox<br/>jail per run (gVisor in prod)"]
  API -->|"outbox: tavan.attempt.completed, tavan.invitation.*, tavan.badge.*"| K[["Kafka"]]
  K --> GR["tavan-grader<br/>scoring, IRT, integrity"]
  GR -->|"judge jobs, grading bundle"| API
  GR -->|"outbox: tavan.attempt.scored"| K
  API & GR --> CORE["Resana Core v2<br/>identity · orgs · billing · messages · consent · approvals · AI"]
```

| Service                               | What it does                                                                                                                                                                                                                                                                                                                                                                         |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `apps/web` (`tavan-web`, :3700)       | Catalogue, test pages, the public badge verification page, candidate pages (attempts, progress, badge wallet), employer pages (assessments, invitations, results, reports, question bank, review queue, members, webhooks, plan) and the team's tools (studio, integrity, accommodations, item reports). Persian first (RTL, Jalali dates, Persian digits), English, light and dark. |
| `apps/player` (`tavan-player`, :3710) | The exam: system check, rules, questions with an IndexedDB answer queue, a server-owned timer with an outage credit, CodeMirror IDE with sample runs, review and receipt, continuing on another device. A separate, minimal app with no third-party origin.                                                                                                                          |
| `apps/api` (`tavan-api`, :8700)       | REST `/v1`, the MCP server `/mcp`, badges (Open Badges 3.0), the transactional outbox, event consumers, the scheduler, Core registration (the manifest).                                                                                                                                                                                                                             |
| `apps/grader` (`tavan-grader`)        | Scores attempts from `tavan.attempt.completed` (IRT for calibrated tests), integrity module (winnowing code similarity, signals), calibration job.                                                                                                                                                                                                                                   |
| `apps/sandbox` (`tavan-sandbox`)      | Runs candidates' code: Python, JavaScript/TypeScript, Java, Go, PHP, C++ and SQL; judge mode with hidden tests and verdicts only.                                                                                                                                                                                                                                                    |

## API, MCP and events

- **REST** `/v1` ([OpenAPI](contracts/openapi/tavan-api.json)) uses RFC 9457 errors, cursor pagination, `Idempotency-Key`, `ETag` and `If-Match`, rate-limit headers and integer rials.
- **MCP** `/mcp/` (accepts Core's exchanged tokens; registered in Core by the manifest):

| Tool                                                                           | Class                                      | Scope                     |
| ------------------------------------------------------------------------------ | ------------------------------------------ | ------------------------- |
| `create_assessment`                                                            | write                                      | `tavan.assessments:write` |
| `search_records`                                                               | read                                       | `tavan.assessments:read`  |
| `invite_to_assessment`                                                         | **outward** (held for a person's approval) | `tavan.invitations:write` |
| `get_attempt_result`                                                           | read                                       | `tavan.results:read`      |
| `list_my_badges`                                                               | read                                       | `tavan.badges:read`       |
| `list_assessments`                                                             | read                                       | `tavan.assessments:read`  |
| `run_code_snippet` (only with `TAVAN_SOHBAT_ENABLED`, for Sohbat's interviews) | write                                      | `tavan.sandbox:write`     |

- **Events** (CloudEvents through the outbox, `contracts/events/`): published `tavan.attempt.completed`, `tavan.attempt.scored`, `tavan.invitation.status_changed`, `tavan.badge.issued`, `tavan.badge.revoked` (ids and statuses only, never a name, an answer or a score); consumed `core.dsr.requested`, `core.user.deleted`, `core.consent.revoked`, `core.entitlement.changed`, `core.org.closed`, `core.member.removed`, `core.product.*`, `core.message.*`, `core.approval.decided`, idempotently through `processed_events`.

## Run it

Use Python 3.14 with `uv`, Node.js 24, pnpm 12.14.0 and Docker Compose. See [installation and the first assessment](docs/getting-started.md) for the test library, the player and a practice attempt.

```sh
make install
make dev
```

The [development stack](compose.yaml) exposes the catalogue on port 3700, the player on 3710, the API on 8700 and the development identity provider on 8790. The Makefile creates a private `.env.dev` on first start.

The [stack guide](docs/stack.md) covers sign-in, tooling, approvals and product events. Use [external Core](docs/external-core.md) for a separately managed installation.

Before offering the library to employers, run the [review inventory](docs/getting-started.md#review-the-library) against a private copy. It lists question versions missing independent review records and tests whose current pass marks still need panel evidence.

Configuration is environment only (`TAVAN_*`): [docs/configuration.md](docs/configuration.md) is generated from the settings classes and checked in CI (`make config-table`).

## Tests

```bash
uv run pytest -m "not integration and not sandbox"     # unit: domain rules, scoring, similarity, manifest and Core scopes, offline engine
uv run pytest -m integration                           # API against real PostgreSQL 18 (Testcontainers, non-superuser role, RLS enforced)
uv run pytest -m sandbox                               # hostile code in real namespaces (needs unshare and root)
pnpm --filter player test && pnpm --filter web test    # Vitest
pnpm --filter web e2e && pnpm --filter player e2e      # Playwright + axe (against `make dev`)
node scripts/check-bundles.mjs                          # after `next build`: no answer key or hidden test in any client file
```

What the suites prove, mapped to the spec's acceptance checklist: an outage of five minutes loses no saved answer and takes no time from the timer (`engine.test.ts`, `timer.test.ts`, `test_practice_and_timer.py`); fork bomb, network, file system, infinite loop and huge output are contained (`test_hostile.py`); no answer key or hidden test appears in any API response or the player (`test_no_secrets.py`, `no-secrets.test.ts`, `check-bundles.mjs`); an employer sees only its own invitations (`test_employer_flow.py`); retake, quota and quiet-hour rules (`test_domain_rules.py`); badges verify and a revocation shows (`test_badges.py`); `invite_to_assessment` is held for approval (`test_mcp.py`, and live on Core v2).

## Security

Answer keys, rubrics and hidden tests are encrypted with a separate key and never leave the API; the sandbox is a jail per run (namespaces, private root, unprivileged uid, `no_new_privs`, rlimits, a seccomp deny-list, an empty capability bounding set) and gVisor, a deny-all NetworkPolicy and a separate node pool in production; the attempt token lives in an httpOnly cookie behind an allow-listed proxy; every table has Row-Level Security on `tenant_id`; integrity signals are evidence for a person, never a verdict. See [docs/threat-model.md](docs/threat-model.md), [docs/adr](docs/adr/README.md) and [docs/runbooks](docs/runbooks/README.md).

## Repository

`apps/{api,grader,sandbox,web,player}` · `packages/{py-common,ui,ts-config}` (`@resana/ui` is the shared design system, vendored) · `contracts/{openapi,events}` · `deploy/{helm,docker,compose,resana}` (`deploy/resana/product.yaml` is the Core manifest, generated by `tavan_api.manifest`) · `platform/core` (Core v2, vendored for its scope table) · `docs/` · `prompts/` · `load/`.

Conventional Commits; releases by release-please; images by `docker buildx bake`; the Helm chart is on `resana-service`.
