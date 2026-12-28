#!/usr/bin/env bash
# Synthetic package/contract checks only. Never execute provider startup modules.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
service="${1:?service required}"
case "$service" in plugin|sync|reminders|memory|notebook|learning|calendar|health|habits|goals) ;; *) echo "unknown service" >&2; exit 2;; esac
python="${WAYPOINT_FIXTURE_PYTHON:-python3}"
fixture="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/waypoint-$service.XXXXXXXX")"
mkdir "$fixture/fictional-home"
export PYTHONDONTWRITEBYTECODE=1
cd "$root"
# Tracked inventory only, excluding generated test artifacts.
"$python" -B ci/source_guard.py
if [[ "$service" == plugin ]]; then
  "$python" -B sync/layout.py pack-app . "$fixture/current-legacy-app.zip"
  (
    cd plugin/web/apps-sdk-ui
    npm ci --ignore-scripts --no-audit --no-fund
    ./node_modules/.bin/tsc --noEmit
    ./node_modules/.bin/vite build
    "$python" -B inline_bundle.py
  )
  (
    cd plugin
    HOME="$fixture/fictional-home" bun test ./*.test.ts
    HOME="$fixture/fictional-home" node --experimental-strip-types --test web/apps-sdk-ui/tests/health-history.test.mjs tests/cal-rem-unit.mts
  )
else
  "$python" -B sync/layout.py assemble . "$fixture/legacy" > "$fixture/legacy-inventory.json"
  legacy="$fixture/legacy"
  if [[ "$service" == sync || "$service" == notebook || "$service" == learning ]]; then
    (cd "$legacy/auth" && npm ci --ignore-scripts --no-audit --no-fund)
  fi
  export HOME="$fixture/fictional-home"
  export PYTHONPATH="$legacy/runtime"
  case "$service" in
    sync)
      (cd "$legacy/auth" && node --test owner-link-result.test.mjs && node read-only-client-check.mjs)
      (cd "$legacy/runtime" && "$python" -B read_only_catalog_check.py)
      ;;
    notebook)
      (cd "$legacy/auth" && node --test notebook-activation.test.mjs notebook-gateway.test.mjs ../integrations/notebook/adapter.test.mjs)
      # Use the real selected adapter with injected fictional provider only.
      (cd "$root" && node notebook/projection/fixture_selected.mjs > "$fixture/notebook-selected.json" &&
        node notebook/projection/fixture_selected.mjs --materialized > "$fixture/notebook-materialized.json" &&
        WAYPOINT_NOTEBOOK_FIXTURE="$fixture/notebook-selected.json" WAYPOINT_NOTEBOOK_MATERIALIZED_FIXTURE="$fixture/notebook-materialized.json" \
          PYTHONPATH="$root" "$python" -B -m unittest -q notebook.projection.test_learning_projection)
      ;;
    learning)
      (cd "$legacy/auth" && node learning-gateway-check.mjs)
      (cd "$legacy" && "$python" -B runtime/learning_gateway_sdk_check.py)
      (cd "$legacy/runtime" && "$python" -B -m unittest -q test_learning_store test_learning_confirmation test_learning_startup)
      (cd "$root/learning/snapshot" && "$python" -B -m unittest -q test_snapshot)
      ;;
    memory)
      # Source-only optional modules exist only in this explicit fixture.
      cp "$root/memory/runtime/"{memory_context,memory_selection,test_memory_selection}.py "$legacy/runtime/"
      (cd "$legacy/runtime" && "$python" -B -m unittest -q test_memory_preview test_memory_selection)
      # Independent parked dated/capture contract uses only fictional input/ledger.
      (cd "$root" && PYTHONPATH="$root" "$python" -B -m unittest -q memory.capture.test_capture memory.capture.test_provider_binding memory.capture.owner_write.test_protocol)
      (cd "$root" && node --test memory/capture/owner_write/owner_gateway.test.mjs)
      # Recent-window pure fixture; no provider dependency/point reads against live memory.
      (cd "$root" && PYTHONPATH="$root" "$python" -B -m unittest -q memory.recent.test_recent)
      # Transport/consent tests use only fictional injected records and keys.
      (cd "$root" && PYTHONPATH="$root" "$python" -B -m unittest -q memory.activation.test_provider_binding memory.activation.test_consent_lease memory.transport.test_protocol)
      (cd "$root" && node --test memory/activation/browser_gateway.test.mjs memory/transport/bridge.test.mjs)
      # provider_rollout is an exact external-source review overlay; its own
      # separate release namespace fixture is not an active monorepo runtime.
      # Never apply the overlay or invoke provider startup in generic CI.
      ;;
    reminders)
      (cd "$legacy/runtime" && "$python" -B -m unittest -q test_reminders_binding)
      PYTHONPATH="$legacy/runtime:$root/reminders/bridge" "$python" -B "$root/reminders/bridge/test_socket.py" -v
      # Parked v2 transport has its own temporary Unix-socket fixture; never invoke a live probe.
      (cd "$root/reminders/v2_transport" && PYTHONPATH="$root/reminders/v2_transport:$legacy/runtime" "$python" -B -m unittest -q test_current_transport)
      # Parked V3: no provider checkout/startup or actual account. The independent
      # external-provider tests remain reviewed source; generic CI uses only
      # fully fabricated local Unix responses and the pinned MCP/UI decoders.
      (cd "$root" && WAYPOINT_FICTIONAL_APP_RESULT="$fixture/reminders-v3-app.json" PYTHONPATH="$root" \
        "$python" -B -m unittest -q reminders.v3_account.test_gateway reminders.v3_account.test_monorepo_fixture)
      (cd "$root" && node --experimental-strip-types reminders/v3_account/check_app_fixture.mts "$fixture/reminders-v3-app.json")
      ;;
    calendar)
      (cd "$legacy/runtime" && "$python" -B -m unittest -q test_calendar_binding)
      (cd "$root/calendar/eventkit" && "$python" -B -m unittest -q test_snapshot test_today_inbox)
      (cd "$root/calendar/today" && PYTHONPATH="$root/calendar/eventkit:$legacy/runtime" "$python" -B -m unittest -q test_agenda test_device_events)
      # Tests can emit a synthetic response file; keep it out of checkout.
      cp -R "$root/calendar/calcom" "$fixture/calcom"
      (cd "$fixture/calcom" && "$python" -B -m unittest -q test_calcom test_composition test_standalone test_today_calcom)
      (cd "$root/calendar/caldav" && "$python" -B -m unittest -q test_reader && "$python" -B fixture_radicale.py)
      ;;
    health)
      cd "$root"; PYTHONPATH="$root" "$python" -B -m unittest -q health.test_sleep_store health.test_daily_aggregate_contract health.test_aggregate_e2e
      PYTHONPATH="$root" "$python" -B -m health.fixture_aggregate_wire > "$fixture/health-aggregate-wire.json"
      "$python" -B -c 'import json,sys; assert json.load(open(sys.argv[1])) == json.load(open(sys.argv[2]))' "$fixture/health-aggregate-wire.json" "$root/health/fixtures/aggregate-read-fictional.json"
      ;;
    habits)
      cd "$root"; PYTHONPATH="$root" "$python" -B -m unittest -q habits.tests.test_progress_store habits.tests.test_native_my_habits
      # Detached native selected current-observation contract; no mounted issuer or store.
      PYTHONPATH="$root" "$python" -B -m unittest -q habits.tests.test_native_current_projection
      ;;
    goals)
      # Separate parked owner-authored SQLite contract, fictional temp stores.
      cd "$root"
      PYTHONPATH="$root" "$python" -B -m unittest -q goals.tests.test_goals_store
      PYTHONPATH="$root" "$python" -B goals/tests/fixture_wire.py > "$fixture/goals-wire.json"
      bun goals/tests/test_goals_wire.ts < "$fixture/goals-wire.json"
      ;;
  esac
fi
cd "$root"; "$python" -B -m unittest discover -s ci -p 'test_*.py' -q
printf 'Verified %s synthetic contract; no service deployment or real provider access.\n' "$service"
