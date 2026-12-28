# Tavan with external Core

Use `compose.external.yaml` by itself in Coolify or Docker Compose 2.24+. It starts the product, migration job and workers on an existing network. It includes no database, broker, identity server, provider keys or demo data.

1. Attach Core, PostgreSQL, Valkey, Kafka and the required proxy and product services to the existing private network `resana-production`. Set `CORE_INTERNAL_URL` to Core's reachable origin and `CORE_PUBLIC_URL` to its public issuer. Omit trailing slashes.
2. Load `deploy/resana/product.yaml` into Core. Set `TAVAN_API_URL=http://tavan-api:8000` and the matching public `TAVAN_WEB_URL` in Core. Provision the `tavan-api` client secret. AI requests go through Core.
3. Provide a PostgreSQL migration role and a restricted runtime role with table and sequence grants, no superuser or RLS bypass. Use `postgresql+asyncpg://` DSNs, a dedicated Valkey database and the Core Kafka bootstrap address. Generate independent high-entropy secrets of at least 32 bytes each.
4. Route the web origin to `tavan-web:3000`. Restrict API traffic to the internal network except for explicitly required public routes. Block public access to internal service endpoints. Verify `/readyz`, sign-in and an authenticated product action before enabling traffic.

Point the player at `tavan-player:3000` and set `TAVAN_PLAYER_URL` on Core. The badge key is base64-encoded PKCS#8 PEM. Use RSA for broad Open Badges verifier support and configure the issuer DID to match your public domain. Use a dedicated grader database role. Code execution defaults to off. Set `TAVAN_SANDBOX_MODE=queue` only after provisioning the isolated sandbox runner on the shared application queue with its own resource limits. This Compose file grants no extra Linux capabilities.

After review, load the included question library into a new database with `docker compose -f compose.external.yaml --profile library run --rm tavan-library`. This job skips a database which already contains tests. Validate assessment content and scoring with human experts before issuing credentials.

## Private network

Every service, including migration jobs, explicitly joins `resana-production` and advertises its product-prefixed service name as a DNS alias. Coolify reads the network name before environment interpolation. Use a literal name in the deployment YAML. For another installation, supply a second Compose file named `network.override.yaml` with the following content and replace `another-private-network` with the existing network name.

```yaml
networks:
  resana-production:
    name: another-private-network
    external: true
```

Load it after `compose.external.yaml` with `docker compose -f compose.external.yaml -f network.override.yaml`. If the deployment accepts one file, merge the override before providing that file to Coolify. Check that the API and migration job resolve the database host on the selected network and that Core can resolve `tavan-api` on port 8000.

## Required settings

`.env.example` lists every setting. In production the API and the webs do not start with a value from the development files, and the webs also need an https address. Before a release, read [backup, restore and rollback](runbooks/backup-restore-rollback.md).

Set these as deployment environment variables through a secret manager. Optional product flags can be provided via `TAVAN_EXTRA_ENV_FILE` to the API and every worker. Keep secrets outside the build context. See [configuration](configuration.md) for formats.

- `CORE_INTERNAL_URL`
- `CORE_PUBLIC_URL`
- `KAFKA_BOOTSTRAP`
- `TAVAN_ANSWER_KEY_SECRET`
- `TAVAN_BADGE_ISSUER_DID`
- `TAVAN_BADGE_SIGNING_KEY`
- `TAVAN_DATABASE_URL`
- `TAVAN_GRADER_DATABASE_URL`
- `TAVAN_INTERNAL_TOKEN`
- `TAVAN_MIGRATION_DATABASE_URL`
- `TAVAN_PLATFORM_CLIENT_SECRET`
- `TAVAN_PLAYER_SESSION_SECRET`
- `TAVAN_PLAYER_URL`
- `TAVAN_PUBLIC_API_URL`
- `TAVAN_REDIS_URL`
- `TAVAN_SECRET_KEY`
- `TAVAN_WEB_SESSION_SECRET`
- `TAVAN_WEB_URL`

Database connections: the API opens at most `replicas x TAVAN_WEB_WORKERS x (TAVAN_DB_POOL_SIZE + TAVAN_DB_MAX_OVERFLOW)` (15 for one replica with the defaults), and each background service at most 10. Keep the sum over all products that share a PostgreSQL server below its `max_connections`, with room for migrations and backups. Prefer more replicas to more `TAVAN_WEB_WORKERS`: the metrics of `/metrics` belong to one process.

Validate the resolved file with `docker compose -f compose.external.yaml config --quiet`. Never print the fully interpolated configuration in logs.

## Receive a coding request from Sohbat

Load the updated Tavan and Sohbat manifests in the same Core and enable both products in the hiring organisation. The dedicated permission is `tavan.sandbox:write` with audience `tavan`. A partner token must identify the `sohbat-api` service and product `sohbat`. Tavan verifies both installations against Core for every request, including result polls. Personal membership remains required for a user token.

Enable `TAVAN_SOHBAT_ENABLED` after provisioning the isolated worker and Redis queue. Use `TAVAN_SANDBOX_MODE=queue` and keep the worker isolated from application credentials. The default off setting refuses execution. A valid request made without a live worker receives a 503. Never fall back to running code inside the API.

Set `SOHBAT_TAVAN_ENABLED` and point `SOHBAT_TAVAN_URL` at Tavan's internal origin. In external compose set `TAVAN_API_URL` for that origin. The interview service supplies an opaque room ID on POST to `/v1/integrations/sohbat/runs` and repeats it as the `room_id` query parameter on GET to `/v1/integrations/sohbat/runs/{id}`. A different room cannot retrieve the run.

## Assessment prompts

In HTTP mode the API registers four [packaged templates](../apps/api/src/tavan_api/prompts/) with Core when the service token URL is configured. This runs independently of the optional product registration flag. The existing `tavan-api` client uses `core.ai:write` for registration and `core.ai:use` for inference. The grader uses the same client. Keep provider credentials and model routing in Core. Prompts request personal data masking. Core must also enable it.

Check for `tavan_prompts_registered` after startup. The API retries failed registrations up to eight times. When `tavan_prompts_unavailable` appears, check the Core token URL, product manifest and permissions, then restart the API. Human review remains required for drafted questions and essay scores. If inference fails, question generation returns 503, essay grading goes to a reviewer, and the other tools retain their rule-based checks and catalogue search.

## Review workflows in Copilot

Recruiters, administrators and hiring managers can review active assessments on `/dashboard` or search the available workflows with Ctrl+K or Cmd+K. Typed searches stay on device.

External Compose sets `RESANA_COPILOT_URL` to the public Core URL followed by `/copilot`. Leave it unset for independent deployments. The workflow selector stays hidden without a configured endpoint and an active organization matching the session. Core rechecks membership and product permissions.

Choose `tavan_library` for this product or `interview_kit` to review hosted Vaght appointments, open Sohbat interviews and active Tavan assessments in order. The optional `pipeline_insights` view covers 7, 30 or 90 days and requires Core model access for a summary. Opening the link prepares a review in a new tab. The user starts the workflow in Core.
