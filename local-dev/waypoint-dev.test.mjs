import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const checkout = fileURLToPath(new URL("../", import.meta.url));

// Exercise the actual npm child entrypoint without touching the shared
// supervisor, its owner record, or either OAuth registration.
function runApp(context = {}) {
  const result = spawnSync("npm", ["run", "dev:app"], {
    cwd: checkout,
    env: {
      PATH: process.env.PATH,
      npm_config_userconfig: "/dev/null",
      npm_config_logs_max: "0",
      npm_config_update_notifier: "false",
      ...context,
    },
    encoding: "utf8",
    timeout: 30000,
  });
  assert.ifError(result.error);
  assert.equal(result.signal, null);
  assert.equal(result.status, 1);
  return result.stderr;
}

test("direct invocation requires the foreground command", () => {
  assert.match(runApp(), /foreground npm run dev/);
});

test("supervisor context alone cannot start an app or OAuth flow", () => {
  assert.match(runApp({
    LOCAL_PLUGIN_DEV_SLUG: "waypoint",
    LOCAL_PLUGIN_DEV_SUPERVISOR_PID: "123",
    LOCAL_PLUGIN_DEV_SUPERVISOR_START_TICKS: "456",
  }), /missing the independently reviewed Local dashboard, Local MCP issuer and authorized development data composition/);
});
