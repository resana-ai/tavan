# Integration requests

For the coordinator; each says which repository or endpoint, what it must do and how Tavan's side is tested.

## Resana Core v2

1. **`POST /platform/v1/skills/extract`** (scope `core.talent:read`): `{text, locale}` returns `{skills: [...]}` from a job ad. Tavan's "suggest components from a job ad" calls it; without it Tavan falls back to keyword matching and says so (`method: "keywords"`). Tested with `test_platform_http` stubs and live: the fallback answered.
2. **Mail from `POST /messages` did not reach Mailpit in the live check** (`channel: email`, status `sent`, Mailpit `SMTPAccepted: 0`). Tavan's invitations by email/SMS depend on it. Request: confirm that Core v2's embedded worker delivers e-mail to `CORE_SMTP_HOST`; Tavan's side is covered by its fake platform.
3. **Checkout for a one-off item**: Tavan buys badge exams through `POST /checkout-sessions` (`item: tavan.exam:<test id>`, `amount` in rials, `tenant: personal:<user>`). Please confirm the payment-return event: Tavan grants the exam credit on `core.invoice.paid` with `metadata.item` starting `tavan.exam:` (needs the item echoed in the event).
4. **Manifest roles `author` and `reviewer`**: Tavan keeps these two roles in its own table (`/v1/org/member-roles`) because Core's `PUT /orgs/{org}/members/{user}/product-roles` is owner/admin only and product-scoped. Request: allow the product service to read them (`GET /orgs/{org}/members/{user}/product-roles` already exists) so Tavan can move to them; until then they live in Tavan.

## Kadr and Niroo (pipeline step "assessment")

5. A pipeline step that calls Tavan's public API with an organisation API key: `POST /v1/assessments/{id}/invitations` with `external_ref = <application id>` and a webhook subscription (`tavan.attempt.scored`, `tavan.invitation.status_changed`) to move the candidate's stage; `GET /v1/attempts/by-ref?external_ref=` to read the result. Tested: `test_employer_flow.py` (by-ref) and the webhook test endpoint.

## Sohbat

6. Tavan serves `POST /v1/integrations/sohbat/runs` (run a snippet in the interview room's editor through the same sandbox) behind `TAVAN_SOHBAT_ENABLED`; Sohbat's side calls it with a service token. Tested with a stub (`test_mcp.py`/integration helpers).

## Vitrin and Masir

7. Consume `tavan.badge.issued` / `tavan.badge.revoked` (personal events, never sent to organisation webhooks): show a verified badge on a professional page with the holder's consent. The event carries `verify_url`.
