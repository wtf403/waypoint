# Waypoint services — public source review

This directory is a source-only snapshot of Waypoint’s service and plugin implementation, alongside the independent native NOOP/Wearable code. It is not an installable app, reviewed release, runtime image or deployed service.

The full private repository and its original Git history remain separate. This public export intentionally excludes private deployment and CI configuration, release packaging and generated artifacts, historical review/provenance metadata, exact account-specific authorization bindings and deployment decisions. It does not replace or weaken those controls. Missing private runtime and packaging components mean the complete private integration, source-inventory checks, build and deployment are not runnable from this snapshot. No provider access or credentials are included or configured. All included tests/fixtures are source review examples, not evidence of a live connection or owner consent. See each remaining service’s source for its interfaces.

For future NOOP upgrades, update the independent native baseline from the upstream project and keep service work under this directory; do not export private service history or configuration into the native public origin. No new service licensing terms are granted by this snapshot; consult the repository owner.
