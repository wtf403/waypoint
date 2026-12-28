import { createHash, randomBytes } from 'node:crypto';

// Source-only adapter. No HTTP routes, storage implementation, or activation.
export const READ_SCOPE = 'https://www.googleapis.com/auth/notebook.readonly';
export const CALLBACK = 'https://waypoint.403.wtf/api/integrations/notebook/oauth/callback';
const AUTH = 'https://accounts.google.com/o/oauth2/v2/auth';
const TOKEN = 'https://oauth2.googleapis.com/token';
const API = 'https://notebook.googleapis.com/v1';
const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const MAX_SELECTED = 12;
const PAGE_SIZE = 50;
const STATE_TTL = 5 * 60_000;
const SNAPSHOT_TTL = 5 * 60_000;
const MAX_JSON = 512 * 1024;
const hash = s => createHash('sha256').update(s).digest('base64url');
const random = () => randomBytes(32).toString('base64url');
const requireThat = ok => { if (!ok) throw new Error('Notebook integration unavailable'); };
const plain = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const bounded = (v, n) => typeof v === 'string' && v.length > 0 && v.length <= n;
const id = v => typeof v === 'string' && ID.test(v);
const iso = v => bounded(v, 64) && /^\d{4}-\d\d-\d\dT/.test(v) && Number.isFinite(Date.parse(v)) ? new Date(v).toISOString() : null;
const label = (v, n) => bounded(v, n) ? v : null;
const states = new Set(['PROCESSING', 'ACTIVE', 'FAILED', 'DELETING']);
const fallback = status => ({ schemaVersion: 1, status });

function publicLink(raw, notebookId = null) {
  if (!bounded(raw, 2048)) return null;
  try {
    const u = new URL(raw);
    // Exclude credentials, signed/tracking query strings and fragments.
    if (u.protocol !== 'https:' || u.username || u.password || u.port || u.search || u.hash) return null;
    if (notebookId !== null && (!['notebook.google.com', 'notebooklm.google.com'].includes(u.hostname) ||
      u.pathname.toLowerCase() !== '/notebook/' + notebookId.toLowerCase())) return null;
    return u.href;
  } catch { return null; }
}
function cleanNotebook(raw, expectedId) {
  requireThat(plain(raw) && id(expectedId) && raw.name === 'notebooks/' + expectedId);
  return { id: expectedId, title: label(raw.displayName, 500), createdAt: iso(raw.createTime) };
}
function cleanSource(raw, notebookId) {
  requireThat(plain(raw) && typeof raw.name === 'string');
  const prefix = 'notebooks/' + notebookId + '/sources/';
  requireThat(raw.name.startsWith(prefix) && id(raw.name.slice(prefix.length)));
  return { id: raw.name.slice(prefix.length), title: label(raw.displayName, 500), mimeType: label(raw.mimeType, 200),
    state: states.has(raw.state) ? raw.state : null, createdAt: iso(raw.createTime), originalUrl: publicLink(raw.originalUrl) };
}
function safeSelection(requested) {
  requireThat(Array.isArray(requested) && requested.length <= MAX_SELECTED);
  const seen = new Set();
  return requested.map(item => {
    requireThat(plain(item) && id(item.id) && Object.keys(item).every(k => ['id', 'openUrl'].includes(k)));
    const notebookId = item.id.toLowerCase();
    requireThat(!seen.has(notebookId));
    seen.add(notebookId);
    const openUrl = item.openUrl == null ? null : publicLink(item.openUrl, notebookId);
    requireThat(item.openUrl == null || openUrl !== null);
    return { id: notebookId, openUrl };
  });
}
function validGrant(g) {
  return plain(g) && bounded(g.grantId, 128) && Number.isSafeInteger(g.revision) && g.revision >= 0 &&
    g.scope === READ_SCOPE && bounded(g.refreshToken, 8192) && Array.isArray(g.selected);
}
async function boundedJson(response) {
  requireThat(response?.ok === true && /application\/json/i.test(response.headers?.get('content-type') ?? '') && response.body);
  const length = Number(response.headers.get('content-length') ?? 0);
  requireThat(Number.isFinite(length) && length <= MAX_JSON);
  const reader = response.body.getReader();
  try {
    const chunks = []; let total = 0;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      total += value.byteLength;
      requireThat(total <= MAX_JSON);
      chunks.push(value);
    }
    const result = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    requireThat(plain(result));
    return result;
  } finally { await reader.cancel().catch(() => {}); reader.releaseLock(); }
}
function validToken(t, first) {
  requireThat(plain(t) && t.token_type === 'Bearer' && bounded(t.access_token, 8192) &&
    Number.isFinite(t.expires_in) && t.expires_in > 0 && t.expires_in <= 7200);
  requireThat(first ? t.scope === READ_SCOPE : (t.scope === undefined || t.scope === READ_SCOPE));
  requireThat(first ? bounded(t.refresh_token, 8192) : (t.refresh_token === undefined || bounded(t.refresh_token, 8192)));
  return t;
}

/**
 * The host supplies existing verified owner/session identity, durable protected
 * transactional pending state and encrypted grant vault, and dedicated secrets.
 * Never derive identity from request JSON or reuse Drive/Cloud credentials.
 * Only the explicit authenticated+CSRF host action may return OAuth URL or change selection.
 */
export function createNotebookAdapter({
  enabled = false, authorizeOwner, pendingStore, vault, readProtected,
  transport = fetch, clock = Date.now,
} = {}) {
  async function owner(ctx, action) {
    const a = await authorizeOwner(ctx, action);
    requireThat(plain(a) && bounded(a.ownerId, 256) && bounded(a.sessionId, 256));
    return { ownerId: a.ownerId, sessionId: a.sessionId };
  }
  async function recheck(ctx, action, previous) {
    const a = await owner(ctx, action);
    requireThat(a.ownerId === previous.ownerId && a.sessionId === previous.sessionId);
  }
  async function clientIdentifier() {
    const clientId = await readProtected('WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_ID');
    requireThat(bounded(clientId, 512));
    return clientId;
  }
  async function secrets() {
    const clientId = await clientIdentifier();
    const clientSecret = await readProtected('WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_SECRET');
    requireThat(bounded(clientId, 512) && bounded(clientSecret, 512));
    return { clientId, clientSecret };
  }
  async function request(url, init = {}) {
    // All call sites use constant Google origins; no user-provided URL goes here.
    requireThat(url === TOKEN || url.startsWith(API + '/notebooks'));
    const response = await transport(url, { ...init, credentials: 'omit', redirect: 'error',
      cache: 'no-store', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(12_000) });
    return await boundedJson(response);
  }
  async function token(fields, first = false) {
    const { clientId, clientSecret } = await secrets();
    return validToken(await request(TOKEN, { method: 'POST',
      headers: { 'content-type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ ...fields, client_id: clientId, client_secret: clientSecret }) }), first);
  }
  async function grantFor(a) {
    const grant = await vault.get(a.ownerId);
    if (grant !== null) requireThat(validGrant(grant));
    return grant;
  }
  async function refresh(ctx, action, a, g) {
    const t = await token({ grant_type: 'refresh_token', refresh_token: g.refreshToken });
    await recheck(ctx, action, a);
    if (t.refresh_token && t.refresh_token !== g.refreshToken) {
      requireThat(await vault.rotateRefresh(a.ownerId, g.grantId, g.refreshToken, t.refresh_token));
    }
    return t.access_token;
  }
  async function get(path, access) {
    return request(API + path, { method: 'GET', headers: { authorization: 'Bearer ' + access, accept: 'application/json' } });
  }
  async function selectedStillCurrent(a, g) {
    const now = await grantFor(a);
    requireThat(now && now.grantId === g.grantId && now.revision === g.revision);
  }
  const run = fn => async (...args) => {
    if (!enabled) return fallback('disconnected');
    try { return await fn(...args); }
    catch { return fallback('unavailable'); }  // Never surface Google body, errors, IDs or credentials.
  };
  return {
    connect: run(async ctx => {
      const a = await owner(ctx, 'connect');
      const existing = await grantFor(a);
      const clientId = await clientIdentifier();
      const state = random(), verifier = random();
      await recheck(ctx, 'connect', a);
      // Cancel any older unconsumed consent for this owner; the host serializes these actions.
      await pendingStore.cancelOwner(a.ownerId);
      await pendingStore.put(hash(state), { ...a, verifier, expiresAt: clock() + STATE_TTL,
        previousGrantId: existing?.grantId ?? null });
      const url = new URL(AUTH);
      url.search = new URLSearchParams({ client_id: clientId, redirect_uri: CALLBACK,
        response_type: 'code', scope: READ_SCOPE, access_type: 'offline',
        include_granted_scopes: 'false', prompt: 'consent', state,
        code_challenge: hash(verifier), code_challenge_method: 'S256' }).toString();
      return { schemaVersion: 1, status: 'consent-required', authorizationUrl: url.href };
    }),
    complete: run(async (ctx, input) => {
      const a = await owner(ctx, 'complete');
      requireThat(plain(input) && bounded(input.state, 128) && bounded(input.code, 4096));
      // consume must atomically match owner/session, delete once, and reject expiry.
      const pending = await pendingStore.consume(hash(input.state), a.ownerId, a.sessionId, clock());
      requireThat(plain(pending) && pending.ownerId === a.ownerId && pending.sessionId === a.sessionId &&
        pending.expiresAt > clock() && bounded(pending.verifier, 128));
      const t = await token({ grant_type: 'authorization_code', code: input.code, redirect_uri: CALLBACK,
        code_verifier: pending.verifier }, true);
      await recheck(ctx, 'complete', a);
      requireThat(await vault.replaceGrant(a.ownerId, pending.previousGrantId, {
        grantId: random(), revision: 0, scope: READ_SCOPE, refreshToken: t.refresh_token, selected: [],
      }));
      return { schemaVersion: 1, status: 'connected' };
    }),
    listCandidates: run(async ctx => {
      const a = await owner(ctx, 'listCandidates'), g = await grantFor(a);
      if (!g) return fallback('disconnected');
      const access = await refresh(ctx, 'listCandidates', a, g);
      const raw = await get('/notebooks?pageSize=' + PAGE_SIZE, access);
      // Candidate browsing is explicit; never run this from the dashboard snapshot.
      const rows = raw.notebooks ?? [];
      requireThat(Array.isArray(rows) && rows.length <= PAGE_SIZE);
      const notebooks = rows.map(r => {
        const notebookId = typeof r?.name === 'string' ? r.name.slice('notebooks/'.length) : null;
        return cleanNotebook(r, notebookId);
      });
      await recheck(ctx, 'listCandidates', a);
      await selectedStillCurrent(a, g);
      return { schemaVersion: 1, status: 'ready', notebooks, truncated: Boolean(raw.nextPageToken) };
    }),
    select: run(async (ctx, requested) => {
      const a = await owner(ctx, 'select'), g = await grantFor(a);
      if (!g) return fallback('disconnected');
      const selected = safeSelection(requested);
      if (selected.length) {
        const access = await refresh(ctx, 'select', a, g);
        for (const entry of selected) {
          await recheck(ctx, 'select', a);
          await selectedStillCurrent(a, g);
          cleanNotebook(await get('/notebooks/' + entry.id, access), entry.id);
        }
      }
      await recheck(ctx, 'select', a);
      requireThat(await vault.replaceSelection(a.ownerId, g.grantId, g.revision, selected));
      return { schemaVersion: 1, status: 'selected', count: selected.length };
    }),
    readSelected: run(async ctx => {
      const a = await owner(ctx, 'readSelected'), g = await grantFor(a);
      if (!g) return fallback('disconnected');
      const selected = safeSelection(g.selected);
      const notebooks = [];
      if (selected.length) {
        const access = await refresh(ctx, 'readSelected', a, g);
        for (const entry of selected) {
          await recheck(ctx, 'readSelected', a);
          await selectedStillCurrent(a, g);
          const base = cleanNotebook(await get('/notebooks/' + entry.id, access), entry.id);
          await recheck(ctx, 'readSelected', a);
          await selectedStillCurrent(a, g);
          const raw = await get('/notebooks/' + entry.id + '/sources?pageSize=' + PAGE_SIZE, access);
          const rows = raw.sources ?? [];
          requireThat(Array.isArray(rows) && rows.length <= PAGE_SIZE);
          const sources = rows.map(s => cleanSource(s, entry.id));
          notebooks.push({ ...base, openUrl: entry.openUrl, sourceCount: sources.length,
            sourceCountTruncated: Boolean(raw.nextPageToken), sources });
        }
      }
      await recheck(ctx, 'readSelected', a);
      await selectedStillCurrent(a, g);
      return { schemaVersion: 1, status: 'ready', observedAt: new Date(clock()).toISOString(),
        expiresInMs: SNAPSHOT_TTL, notebooks };
    }),
    disconnect: run(async ctx => {
      const a = await owner(ctx, 'disconnect'), g = await grantFor(a);
      await pendingStore.cancelOwner(a.ownerId);
      if (g) requireThat(await vault.remove(a.ownerId, g.grantId));
      // Host tells the owner how to revoke the dedicated Google grant separately.
      return fallback('disconnected');
    }),
  };
}
