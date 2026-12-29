# Rotating the badge signing key

**What it means.** Planned rotation or suspected key compromise.

**Check.**

The DID document (`/.well-known/did.json`) lists every issuer key with its validity period.

**Fix.**

1. Generate a new key into Vault (`TAVAN_BADGE_SIGNING_KEY`), keep the previous public key in the DID document.
2. Roll the API pods; new badges are signed with the new key, old ones keep verifying through the previous key.
3. On compromise: revoke affected badges (Status List) and re-issue; announce on the verification page.
