# Parked owner Web GitHub authorization output validator

Source-only prerequisite of the independently reviewed first-party owner
login contract. **Not mounted or authorized:** the active immutable auth
release `63298b0cb5a7/auth` and private source still require exact source
lineage reconciliation, followed by separate owner approval. The existing
public disconnected dashboard and current OAuth/legacy/MCP/native routes,
owner linking, callback, provider configuration and cookie handling stay
unchanged. No new OAuth flow, client, session, data read, route, provider
request, scope or credential access is provided by this module.

`createOwnerGithubAuthorizationURLValidator(enabled=false, configuredClientId)`
returns a pure Boolean validator; default OFF for absent, false, invalid or
untrusted composition. An enabled caller **must** be the future independently
reviewed owner-only first-party issuer closure, with `configuredClientId`
from the existing original protected issuer configuration, not a browser,
request, route argument, merged enrollment or maintenance state. The caller
checks the actual library-produced URL only after normal explicit same-origin
sign-in action, existing owner policy, and supported Better Auth social login.
No client secret, signing key, authorization code, verifier, cookie or session is read here; only the generated URL state/challenge representation is transiently inspected.

The observed installed Better Auth 1.7.32 `github.mjs`,
`create-authorization-url.mjs`, `sign-in.mjs`, state and challenge code emit
exactly the regular GitHub identity authorize destination, `response_type=code`,
configured `client_id`, 32-character state, `scope=read:user user:email`,
existing configured HTTPS `redirect_uri=https://waypoint.403.wtf/auth/callback`,
`code_challenge_method=S256` and canonical unpadded 43-character SHA-256
base64url challenge. No login hint, prompt, additional params, scope override,
OIDC nonce, arbitrary callback, repo or offline access scope is part of this
existing fixed provider invocation. These findings are source inspection, not
actual registration, callback or live identity verification.

The helper allows exactly those seven distinct nonempty bounded parameter
names and values, canonical URLSearchParams serialization (used by the pinned
provider), fixed HTTPS origin/path only, exact trusted configured identity,
exact existing registered callback and identity-only scope string. Alternate
origins/ports/path, userinfo, fragments, extra/duplicate/encoded/empty names,
malformed/ambiguous encoding, alternate scope, extra tokens, client secret,
code/verifier, unexpected callback/state/challenge format fail closed. A
change in the installed provider output shape requires re-review, not relaxed
validation. This is **only** representation and destination validation; it
does not generate, verify, persist, compare across requests or reconstruct
OAuth state or PKCE. Existing Better Auth must still generate and verify state,
code verifier/challenge and session binding on its normal existing callback.

The return value is strictly Boolean; no URL, state, challenge, client ID,
error text, or cookie is returned or logged. The future owner sign-in closure
must pass the **exact original library-generated URL** on acceptance, never a
rebuilt URL, and preserve its normal state cookies verbatim through existing
multiple-Set-Cookie handling. Never log, store, reflect, or send state,
challenge, provider query, cookies, authorization codes, raw library responses
or account identity to telemetry. Validate the actual response shape and
cookie forwarding separately on the reconciled active source, retain exact
registered `/auth/callback`, and inspect existing callback logging policy
before activation. No new callback path or scope requested. A successful pure
check is not an authenticated session, consent or data-connection receipt.

The module is explicitly source-only under `sync/source-layout.json` and
kept outside the legacy/deployment assembly. No active imports or entrypoints.
A future implementation still requires independent review of reconciled
current auth lineage, normal provider response/state/PKCE/cookie semantics,
exact private owner-only policy, trusted current session, strict CSRF/action
boundary, explicit genuine user consent if needed, and actual Mac/iPhone
browser acceptance. Keep the approved public root disconnected; no dead CTA,
provider fetch, or live data access is enabled here.
