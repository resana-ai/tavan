# Sandbox queue wait (95% under 2 s)

**What it means.** Sample runs wait too long, or `sandbox-unavailable` (503) is returned and coding sections' clocks are paused.

**Check.**

1. `XLEN tavan:runs` and the consumer group lag in Valkey db 21; `tavan_sandbox_queue_length`.
2. Sandbox pod logs (`sandbox_start`, failures); node pool capacity.

**Fix.**

- KEDA scales on the stream; raise `maxReplicas` or the pool size.
- A poisoned run (a language runtime update that fails to start): pin the previous image and rebuild (monthly job), run the judge regression tests before replacing.
- While the sandbox is down, candidates are not penalised: their coding timer is paused and final judging happens later.

## While it is off (`TAVAN_SANDBOX_MODE=off`)

- A test with a code or SQL question cannot be published, sent, sold or started (409 `code-questions-off`,
  `code-test-not-open`), and the pages say why. Practice goes on without its code questions.
- An attempt that already had one goes on: its clock runs, the code is saved, and it is in no score. The result stays
  provisional (`pending_reasons` holds `judge`). The grader asks again by itself and finishes it once running code is on.

## Switching it on

Running people's code is off in the chart: without a worker the API answers `sandbox-unavailable` at once. Before it is
switched on in an environment:

1. Run the jail tests there as root with none skipped (`apps/sandbox/tests`), on a node with the gVisor runtime class.
2. Set `components.sandbox.enabled: true` and `config.TAVAN_SANDBOX_MODE: "queue"` in the same change.
3. Run one sample per language, then one that opens a network connection and one that never ends. The last two must fail.
