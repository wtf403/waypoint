// Socket readiness belongs to the approved application composition.
// Until that composition is available, exit before the supervisor starts auth.
const {
  LOCAL_PLUGIN_DEV_SLUG: slug,
  LOCAL_PLUGIN_DEV_SUPERVISOR_PID: pid,
  LOCAL_PLUGIN_DEV_SUPERVISOR_START_TICKS: start,
} = process.env;
const hasSupervisorContext = slug === "waypoint" &&
  /^[1-9][0-9]*$/.test(pid ?? "") && /^[1-9][0-9]*$/.test(start ?? "");

console.error(hasSupervisorContext
  ? "Waypoint Local unavailable: missing the independently reviewed Local dashboard, Local MCP issuer and authorized development data composition. See local-dev/README.md."
  : "Start Waypoint Local from the registered checkout with foreground npm run dev.");
process.exitCode = 1;
