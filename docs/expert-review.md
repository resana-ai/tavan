# Independent review of Tavan library content

The content lead coordinates this process. Reviewers use their own authorized Tavan staff sessions. A recruiter account, a shared link and a filled-in worksheet do not grant review access.

## Prepare the private review packet

From a trusted Tavan operations checkout with the intended library database configured, run a read-only snapshot under a private directory outside the checkout.

```sh
umask 077
packet_dir="$(mktemp -d)"
uv run --frozen --package tavan-api python -m tavan_api.review_inventory \
  --review-package > "$packet_dir/review.json"
```

Keep this file in the approved restricted workspace. It contains internal identifiers, versions, pass marks and blank ratings. Question text, answer keys, employee identities, candidate work and employer items are excluded. Never put a completed worksheet into a source repository, public form, chat or model request.

1. Pick one entry in `review_package`. Match its `test_id`, `slug`, `version` and `current_cut_score` against the staff library. A starting mark has no panel evidence.
2. Inspect the `exam` and `practice` groups. Each entry identifies the exact question version, language, type, points and current review result. A question can appear under several tests. Check `needs_question_review` separately for questions outside active blueprints.
3. Open `review_path` inside the authorized Tavan deployment. Use the English prefix `/en` for the English view. Sign in with a named staff identity authorized for Tavan operations. The inventory path alone grants no access.

## Review one version at a time

Open **Exam** or **Practice**, then the specific question. Verify its version, wording, choices, marks and alternatives for nonvisual readers. Consider whether the language or examples introduce unintended bias. The review screen omits answer keys. Have the designated specialist verify answer correctness and scoring through the authorized content process before approving. Request a scoring revision if that check cannot be completed.

A reviewer must be independent of the author. Choose approval only after all checks. Otherwise select a revision for wording, scoring, accessibility or fairness. Check the confirmation box and record the final decision. The service records the signed-in account and the version. A second decision cannot overwrite the first. Changes require a new item version and a fresh review. If Tavan reports a version conflict, regenerate the packet and open the current library record.

## Record a panel mark

Once the exam pool has independent approval, arrange **5 to 30** qualified reviewers who did not author the questions. The coordinator verifies each person's identity and maintains their individual sign-offs privately. The panel form records a staff-confirmed submission. It cannot independently prove who supplied a rating.

- Use the original `draft.expected_version` and `draft.question_versions` for that entry. Keep all the item IDs. Do not copy a sheet forward by rewriting its versions.
- Every panel member supplies a distinct, stable `expert_id` and an independent numeric rating from 0 to 1 for **each exam item**. The rating estimates how likely a minimally qualified candidate is to answer correctly. A blank cell means pending. Zero is a real rating.
- Paste that **one entry** with `test_id` and completed `draft` into **Expert panel ratings**. Check the members and versions before confirming. On submission Tavan computes each member’s mean probability, averages the resulting percentages, rounds to one decimal place and creates a new test version. Existing attempts retain their version.
- Run the inventory again and check the new version, its mark and `panel_matches_current_exam`. A panel saved without a version binding is insufficient for paid library exam access.

## Release check

```sh
uv run --frozen --package tavan-api python -m tavan_api.review_inventory \
  --require-evidence > "$packet_dir/remaining.json"
```

Exit status 1 signals missing content, pending questions, a missing panel or a mismatch with the current exam pool. Inspect the report and address outstanding work. An unexpected failure requires investigation before relying on any output. Exit status 0 checks recorded evidence only. It does not certify professional quality, confirm expert credentials or activate billing.

With checkout enabled, a paid library badge exam requires the current exam pool and its panel evidence to match. Pending review returns `409` with `library-review-pending` before payment. The broader release check includes practice questions. The check leaves pricing, payment-provider settings and other product entitlements unchanged.
