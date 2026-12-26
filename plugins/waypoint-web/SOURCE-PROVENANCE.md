# Source and distribution boundaries

The root repository is a fork of NOOP. Its existing license is PolyForm
Noncommercial 1.0.0 for original NOOP code and documentation, with the
existing Required Notice Copyright 2026 NoopApp, plus third-party terms as
documented in the repository. No new license is granted by this source-review
candidate, no root notice is removed, and commercial use is not implied.
Before publication, the owner must confirm the intended scope and ownership/
redistribution rights for the separately authored Waypoint client/scaffold,
and any choice of separate license. Do not claim a commercial license from
the existing root license.

The isolated client has no server, provider account, credentials, hardware
protocol implementation, native code, decompiled code, device/health dataset,
vendor image, font or other opaque assets. Client UI components and typed
contracts were authored for the Waypoint dashboard; no published build or
runtime configuration is copied here. Earlier public input app/index.html at
commit 1b9404dc0cce9dc319b4f122e4a8564a7af91bf6 is a provenance pointer, not
a replacement or permission to redistribute other private source.

The package lock references dependencies without vendoring their code.
Verified exact direct cached package metadata: @openai/apps-sdk-ui 0.2.2,
React/ReactDOM 19.0.0, TailwindCSS and @tailwindcss/vite 4.1.17, Vite 6.3.5,
and React types MIT; TypeScript 5.8.3 Apache-2.0. The lock includes
transitive packages with their own licenses, including Lightning CSS MPL-2.0
build tooling and format 0.2.2 (legacy MIT declaration in its package
metadata). Public source review contains no node_modules, compiled JS/CSS,
vendor fonts or copied dependency licenses. Transient build verification
does not publish these binaries. Any future packaged compiled UI must
independently verify all distribution notices, assets and licenses.

No real technical registration ID, token, account receipt, OAuth config,
real measurements, private source or deployed HTML belongs in the public
source archive. The synthetic examples are illustrative only.
