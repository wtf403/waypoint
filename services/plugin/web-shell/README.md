# Waypoint Web shell

Separate stable install-once Web distribution: only plugin.json, generated
mcp.json and a sanitized project-owned PNG icon. The server-delivered UI and
read-only tools live at the canonical MCP endpoint, not inside this archive.

Current contract is intentionally not enrolled: the client and approved
callback are null and the live canonical route is unavailable. The main-push
workflow validates the source and publishes no Web ZIP until the actual
canonical public client, exact ChatGPT callback, live HTTPS discovery/challenge,
successful real owner Connect, actual upload/sidebar verification and
distribution are reviewed for the exact shell bytes in the protected
WAYPOINT_WEB_SHELL_REVIEW setting. Use the existing template's private
review-only candidate process for owner upload/Connect verification before
authorizing the release. Never substitute an existing legacy broad/offline
client or a fabricated app ID. No secrets or tokens belong in the shell.

Only bump this shell version for its manifest, icon, endpoint, client or auth
contract changes. A GitHub Actions/Coolify update to compatible MCP tools and
server-side view assets does not require a new ZIP. A versioned published
shell is immutable; the build/release job leaves prior known-good versions
downloadable if the next candidate is missing or blocked.

Every privately reviewed hosted image or app-only candidate, and the existing
shell verification job, retains the same verbatim shell source separately as
the `waypoint-web-shell-SOURCE-NOT-INSTALLABLE` Actions artifact. The
`plugin-shell-SOURCE-NOT-INSTALLABLE/` directory contains the checked-in
manifest, OAuth contract, PNG and source checksums plus a warning; deliberately
no generated mcp.json or installer ZIP. It does not change the app-only
deployment archive or imply any approval. Build this directory locally with
`python3 -B plugin/web-shell/build.py --source-only --out "$TMPDIR/your-new-shell-review"`
only if the output path is new. The installed package is still a separate,
gated distribution, unchanged by compatible service releases.

### First import without an existing App reference

The desktop marketplace pins `plugin/desktop`. It does not enroll an account
on ChatGPT Web or iPhone. On Web, a private installer has exactly three
members: `plugin.json`, `mcp.json`, `assets/icon.png`. There is no embedded
app ID, code, bearer or client secret. Both qualified build paths stage those
exact archived bytes separately as `plugin-shell/` for inspection; upload
the matching ZIP, not the whole repository. The canonical server implements
the global `life_os.open` entrypoint using mcp-use; the host supplies Open.

1. **Operator, GitHub + issuer:** provision the dedicated public S256 client
   once with the exact ChatGPT callback and only `waypoint.canonical.read`.
   Review the configured canonical resource, issuer and GitHub path; set the
   public ID/callback in `contract.json`. This specific issuer currently has
   no DCR or CIMD: do not switch the shell mode to pretend it can self-register.
2. **Operator, GitHub Actions:** on the exact private main commit use
   **Prepare first private Waypoint Connect candidate**. The protected
   `waypoint-private-web-shell-review` environment needs a current
   `WAYPOINT_WEB_CANDIDATE_REVIEW` matching the fields in
   `review_candidate.py`. It attests only that the operator approved a private
   test import, not that Connect worked. A missing live canonical challenge,
   approved client, matching deployment review or permission produces no ZIP.
   This workflow does not release a plugin, create a client or grant access.
3. **Recipient, ChatGPT Web:** import the owner-reviewed ZIP in Plugins and
   choose **Connect**. Follow the normal redirect to GitHub; consent to the
   displayed scope if you want the connection. Verify the sidebar opens.
   **iPhone, same ChatGPT account:** open the installed plugin from Plugins
   and use **Open**. Verify the real dashboard renders there. Neither HTTP
   metadata nor a desktop-only check proves that mobile step.
4. Only after real Web import, Connect, sidebar and iPhone Open checks, issue
   the separate protected distribution review including
   `actual_iphone_open_verified: true` and the candidate ZIP SHA-256. The
   release builder checks identical bytes. Compatible future hosted UI and
   tool updates do not change the ZIP; endpoint, permission or identity
   changes require a shell review and appropriate reauthorization.

**Contabo reviewed target is a plan, not an installation.** From a committed checkout run
`python3 -B deploy/contabo/setup.py`. This is the shared offline preflight;
the Waypoint profile names only its current private canonical image, stable
shells and exact read scope. It checks the tracked source and prints its
handoff; it does not fetch, install, deploy, provision or enroll anything.
Candidate and rollback must both be verified immutable image digests before
planning a rollout. The Compose file is default-off and has no published
ports. Specify a dedicated socket group and trusted same-host mounts first.
reviewed target's local authority socket cannot be reused from a separate Contabo VPS;
never copy issuer data, credentials or native state as a substitute. For
private ingress, attach the independently approved same-host reverse proxy to
the private network, preserving the current root, OAuth callback and legacy
paths. No operator action or deployment is performed by this recipe.
