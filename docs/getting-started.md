# First session with Tavan

Skill assessments, coding exercises and verifiable badges [Open the interactive guide](explore.html) from a checkout in your browser, or follow the workflow below against a private development environment.

## Install the locked dependencies

Run these commands in the repository root. Use Python 3.14 with `uv`, Node.js 24 and pnpm 12.14.0, GNU Make and Docker Compose with Watch support. Use a clean environment, synthetic people and private development storage. Keep live delivery destinations and provider credentials out of the demo.

```sh
make install
```

[The install target](../Makefile) resolves this repository's Python workspace with `uv sync --locked --all-packages` and its JavaScript workspace with `pnpm install --frozen-lockfile`. The [Python manifest](../pyproject.toml) and [Node manifest](../package.json) specify the toolchain. Reserve the ports below or run just one product stack at a time.

## Start the exam services

```sh
make dev
```

The [Makefile](../Makefile) invokes the development settings generator, preserving an existing `.env.dev`, then starts [Compose](../compose.yaml). Keep these generated settings private. The migration service loads the assessment library. `make seed-demo` in a second terminal adds fictional records to the development stack.

| Address                        | Purpose                                              |
| ------------------------------ | ---------------------------------------------------- |
| `http://localhost:3700`        | Catalogue, employer workspace and badge verification |
| `http://localhost:3710`        | Exam player                                          |
| `http://localhost:8700/readyz` | API readiness                                        |
| `http://localhost:8790`        | Development sign-in service                          |

## Trace one practice attempt

```mermaid
sequenceDiagram
    participant R as Reviewer
    participant A as Tavan API
    participant P as Exam player
    participant Q as Local answer queue
    participant G as Grader
    R->>A: Approve assessment version
    A-->>P: Start a versioned attempt
    P->>Q: Keep a pending answer
    Q->>A: Send or retry a save
    A-->>P: Confirm saved revision and time
    P->>A: Submit the final attempt
    A->>G: Publish completion through the outbox
    G-->>A: Return scores and review signals
    R->>A: Examine the evidence
```

1. Choose a non-coding practice test with a development persona. Complete the system check, review the rules and start a practice attempt.
2. Select an answer, confirm the saved state and revisit the question. A pending answer remains in that browser until the server acknowledges it. Keep the same device during an interruption. The server owns the timer and bounds any outage credit.
3. Use the review page to check unanswered questions. Submit once and keep the receipt. A receipt confirms submission. Scoring may finish later.
4. In the recruiter workspace, review the assessment blueprint before publishing. Previously issued invitations retain their assigned version. Examine results and integrity signals before a person decides the next step.

## Review the library

With the API environment configured for a private, migrated copy of the catalogue, run this check from the repository root.

```sh
uv run --frozen --package tavan-api python -m tavan_api.review_inventory --require-evidence
```

The command runs a read-only transaction. The report lists active and pilot question versions in Tavan’s library and practice pools that lack a recorded author or an independent reviewer. It also identifies active tests by slug and version when a panel has not set that version’s pass mark. It omits question wording, answers, reviewer identities, employer content and attempts. Keep this internal checklist with the content team.

The optional flag returns exit status 1 for missing evidence or an empty library. Omit it to print the same inventory for planning. A recorded reviewer ID does not establish that the review was adequate. Content specialists still need to check wording, answers, scoring and bias, then confirm the pass mark on the exact version under review. Changing a blueprint requires a new panel decision.

## Check the assistant and grader

Ask for the active assessments. `tavan.list_assessments` reads the authorized workspace. Publication and invitations are distinct actions. Review the selected version, delivery scope and recipient before approving any outward action.

Check [answer-save latency](runbooks/answer-save-latency.md) if acknowledgements stall. For a submitted attempt without a result, inspect completion delivery and the grader separately. Coding tasks require the separately isolated execution service described by [the sandbox architecture](adr/0003-sandbox-jail-and-gvisor.md).

## Verify and stop

In a second terminal, check the API readiness endpoint and open the product reference. The first request checks service readiness. The second checks the public documentation route.

```sh
curl -fsS http://localhost:8700/readyz
curl -fsS http://localhost:3700/reference/index.html -o /dev/null
```

Stop the foreground Watch session with Ctrl+C. To stop any remaining Compose services while retaining data, use `docker compose stop`. The Makefile's `make down` removes development volumes. Keep that reset separate from a normal stop.

## Connect to Resana

For a separately managed instance, follow [external Core](external-core.md). Register [the product manifest](../deploy/resana/product.yaml), set the service origins, provision the declared client and check the user's organization and scopes. Use [the configuration table](configuration.md) for environment variables. [Assistant actions](agent-actions.md) maps tools to HTTP operations and approval rules. Browse the [OpenAPI contract](../contracts/openapi/tavan-api.json) for request and response shapes.

See [assessment planning](assessment-planning.md) and [the player’s offline queue](adr/0005-player-bff-and-offline-queue.md). [Runbooks](runbooks/README.md) cover recovery and service health.
