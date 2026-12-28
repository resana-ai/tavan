# Architecture decision records

| #                                                     | Decision                                                                                 | Status   |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------------- | -------- |
| [0001](0001-record-architecture-decisions.md)         | Record architecture decisions                                                            | accepted |
| [0002](0002-python-services.md)                       | Python services, not Go                                                                  | accepted |
| [0003](0003-sandbox-jail-and-gvisor.md)               | The sandbox jail: namespaces locally, gVisor in production                               | accepted |
| [0004](0004-sandbox-hardening.md)                     | Sandbox hardening: a syscall deny-list and an empty capability bounding set              | accepted |
| [0005](0005-player-bff-and-offline-queue.md)          | The player: a separate app, an httpOnly attempt token and an IndexedDB answer queue      | accepted |
| [0006](0006-codemirror-instead-of-monaco.md)          | CodeMirror 6 instead of Monaco                                                           | accepted |
| [0007](0007-server-owned-timer-with-outage-credit.md) | A server-owned clock with an outage credit                                               | accepted |
| [0008](0008-answer-keys-and-hidden-tests.md)          | Answer keys and hidden tests never leave the API                                         | accepted |
| [0009](0009-signals-are-not-verdicts.md)              | Integrity signals are evidence for a person, never a verdict                             | accepted |
| [0010](0010-open-badges-and-status-list.md)           | Badges: Open Badges 3.0 credentials as JWS, a did:web issuer and a Bitstring Status List | accepted |
| [0011](0011-run-on-resana-core-v2.md)                 | Tavan runs on Resana Core v2                                                             | accepted |
| [0012](0012-one-bilingual-message-source.md)          | One bilingual message source per web app                                                 | accepted |
| [0013](0013-one-schema-with-row-level-security.md)    | Row-Level Security on `tenant_id` for every table                                        | accepted |
| [0014](0014-dev-identity-provider.md)                 | A dev identity provider for laptops and CI                                               | accepted |
