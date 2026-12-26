#!/bin/sh
# Called as ordinary CI runner user inside a fresh network namespace.
set -eu
: "${1:?explicit disposable fixture output directory}"
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out="$1"
cd "$ROOT/ui"
node node_modules/typescript/bin/tsc --noEmit
bun test tests/calendar-contract.test.ts tests/host-resource-id.test.ts tests/learning-study.test.ts tests/reminders-contract.test.tsx
bun tests/memory.test.ts
mkdir "$out/health-contract"
node node_modules/typescript/bin/tsc --target ES2022 --module commonjs --outDir "$out/health-contract" --skipLibCheck src/health-contract.ts src/health-example.ts
HEALTH_TEST_BUILD="$out/health-contract" node --test tests/health-contract.test.cjs
node node_modules/vite/bin/vite.js build --configLoader runner
python3 -B inline_bundle.py
# Generated files remain transient. They must never reach the source archive.
cd "$ROOT"
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
