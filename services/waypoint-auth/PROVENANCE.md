# Source provenance

These separately maintained Waypoint source modules are carried forward from reviewed deployed source, not copied from the NOOP upstream app. The reviewed deployed baseline was a versioned source release rather than a Git checkout, so the file hashes below identify the exact known source bytes; no upstream Git commit is claimed for that baseline.

| Source file | Reviewed baseline SHA-256 | Corrected SHA-256 |
|---|---|---|
| `native-apple-policy.mjs` | `0cf38f93cedbfcae3d4248702d742122d4183c0fc4afaaae3484246521e1cf64` | `3d57408f3d7f903c8298d17273e8efb19cc3ea12b90908e0c9ae45bcb6621a3e` |
| `native-apple-route.mjs` | `4286503fc34734e8788d7ca6ea219a3193bd7ae50e948a7bfde01c40af570943` | `1f3fa566c684dd9ea5e0ee5e98a1d9ac524954bad233e78cb3e1c9295e2897da` |
| `native-apple-store.mjs` | `2476f4d802543e3a7e35fa50be7716a2a49d40fe130fd90952b325a0d059d709` | `81b9fc31704e163433e94c2c764e766fdd485eebddfaeb73047f25c6d356e722` |

The synthetic contract fixture is independently maintained with the overlay. Its SHA-256 is `cf7d25720bd59f69fe4cb4ed1d0d515c259f63025347309eb3381bb324380404`. The dependency `jose` 6.3.1 is pinned using the same integrity and public npm registry metadata as the reviewed service dependency lock; the third-party dependency remains MIT-licensed and is not vendored.

The parent repository's NOOP license remains unchanged and applies to the code covered by its own scope. No additional license grant or ownership assertion is made for this independently maintained overlay by this provenance note; existing rights and applicable terms are preserved. The source is included at the repository owner's direction; do not infer a license for separate private components or host configuration.
