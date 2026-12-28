#!/bin/bash
# Source-only verification of the committed real React app and MCP framework
# candidate. This does not verify/approve a live provider, UI ingress, package
# publication or the exact protected deployment source inventory.
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
[ "$(pwd -P)" = "$repo" ] || { echo 'Run from the Waypoint monorepo root' >&2; exit 1; }
python3 -B local-dev/verify_public_source.py
[ "$(node --version)" = v22.23.4 ] || { echo 'Node v22.23.4 required' >&2; exit 1; }
cache=${WAYPOINT_DEV_NPM_CACHE:-$HOME/.npm}
[ -d "$cache" ] || { echo 'The approved offline npm cache is unavailable' >&2; exit 1; }
work=$(mktemp -d /tmp/waypoint-plugin-source.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
mkdir -m 700 "$work/home"
# Copy only the committed plugin source and fixture issuer dependency sources;
# no untracked .env, host state, provider records or production credentials.
git archive HEAD services/plugin services/sync/auth | tar -x -C "$work"
# All dependency operations use the offline cache; no ambient env or network.
unshare -n env -i PATH="$PATH" HOME="$work/home" WORK="$work" \
  npm_config_cache="$cache" npm_config_offline=true npm_config_ignore_scripts=true \
  npm_config_audit=false npm_config_fund=false MCP_USE_ANONYMIZED_TELEMETRY=false \
  bash -c '
set -euo pipefail
ip link set lo up
cd "$WORK/services/plugin/web/apps-sdk-ui"
npm ci --offline --ignore-scripts --no-audit --no-fund
./node_modules/.bin/tsc --noEmit
./node_modules/.bin/vite build
python3 -B inline_bundle.py
cmp Waypoint-Apps-SDK-UI.html ../../app/index.html
printf "Verified byte-exact committed React app resource.\n"
node --experimental-strip-types --test tests/health-history.test.mjs
cd "$WORK/services/plugin/mcp-use-v2"
npm ci --offline --ignore-scripts --no-audit --no-fund
npm run build
npm run typecheck
node --experimental-strip-types verify_contract.mjs
npm run build:inline
node verify_canonical.mjs
(cd ../../sync/auth && npm ci --offline --ignore-scripts --no-audit --no-fund)
node verify_issuer_composition.mjs
printf "Source-only React/MCP and synthetic issuer checks passed; no live provider/readiness/release claim.\n"
'
