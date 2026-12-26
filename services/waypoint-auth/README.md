# Waypoint Apple Auth source overlay

This independently maintained source-only module set fixes the owner-link response in the existing Waypoint Apple sign-in verification service. It is not a standalone HTTP service, a public identity provider, or a deployment. It does not contain the production service composition, credentials, account configuration, state, host files or native app assets. It does not modify NOOP, its device-side architecture, or its upstream license.

For verified V2 Apple credentials only, the route may return a typed `owner_link_required` response with the verified subject's exact retained request identifier and expiry. This response does not grant a session or approve an owner link. Generic denials and the legacy flow remain fail-closed. Authentication, bound identity verification, approval, existing server composition and existing protected configuration are separate prerequisites.

## Validate locally

Use Node.js 22.23.4 or later. Install the single pinned dependency without running install lifecycle scripts and run the synthetic contract tests:

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm test
```

Tests use fictional identities and isolated in-memory storage. They do not contact Apple, the actual service, or an owner account. The package is marked private to prevent npm publication.

## Release boundary

Repository CI validates source and synthetic contracts only. It has no deploy step, provider connection, production key or deployment credential. Applying this overlay to a real service requires a separately reviewed and approved, auth-only deployment workflow, an exact base and desired source ledger, independent integration checks against the current service composition, and a rollback-ready release. Do not treat a green CI result as a deployed release or a successful real sign-in.

See [source provenance](PROVENANCE.md) for reviewed file identities and licensing boundaries.
