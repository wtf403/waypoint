import {validWidgetStats} from './widget-projection.mjs';

const ORIGIN = 'https://waypoint.403.wtf';
export const OWNER_AGGREGATE_PATH = '/owner/home/aggregate';
export const OWNER_AGGREGATE_SCOPE = 'waypoint.browser.home.aggregate.read';
const headers = {'cache-control': 'private, no-store', 'x-content-type-options': 'nosniff'};
const empty = (status, extra) => new Response(null, {status, headers: {...headers, ...extra}});
const identifier = value => typeof value === 'string' && /^[!-~]{1,256}$/.test(value);

// The future HTTP adapter must supply the single, validated raw Host, the
// unnormalized target (including any query), and actual body presence.
// authorize must consult the independent current owner approval on every call.
// readStats is the service-owned private widget reader, with no browser token.
export function createOwnerAggregateHandler({issuer, authorize, readStats} = {}) {
  if (typeof issuer?.currentOwnerSession !== 'function' ||
      typeof authorize !== 'function' || typeof readStats !== 'function') {
    throw new Error('Owner aggregate dependencies required');
  }
  async function principal(request) {
    const verified = await issuer.currentOwnerSession(request.headers);
    const ownerId = verified?.user?.id;
    const sessionId = verified?.session?.id;
    if (!identifier(ownerId) || !identifier(sessionId)) return null;
    return Object.freeze({ownerId, sessionId, scope: OWNER_AGGREGATE_SCOPE});
  }
  async function allowed(subject) {
    const grant = await authorize(subject);
    return grant?.active === true && grant.ownerId === subject.ownerId &&
      grant.sessionId === subject.sessionId && grant.scope === subject.scope &&
      Number.isSafeInteger(grant.expiresAt) && grant.expiresAt > Date.now();
  }
  return async (request, {rawHost, rawTarget, bodyPresent} = {}) => {
    if (rawHost !== 'waypoint.403.wtf' || rawTarget !== OWNER_AGGREGATE_PATH ||
        request.url !== ORIGIN + OWNER_AGGREGATE_PATH) return empty(404);
    if (request.method !== 'GET') return empty(405, {allow: 'GET'});
    if (bodyPresent !== false || request.body !== null ||
        ![null, '0'].includes(request.headers.get('content-length')) ||
        request.headers.has('transfer-encoding') || request.headers.has('authorization') ||
        ![null, ORIGIN].includes(request.headers.get('origin')) ||
        request.headers.get('sec-fetch-site') !== 'same-origin') return empty(403);

    try {
      const subject = await principal(request);
      if (!subject || !await allowed(subject)) return empty(403);
      const stats = await readStats();
      if (!validWidgetStats(stats) || stats.availability !== 'ready') return empty(503);
      const current = await principal(request);
      if (!current || current.ownerId !== subject.ownerId ||
          current.sessionId !== subject.sessionId || !await allowed(current)) return empty(403);
      return Response.json({schemaVersion: 1, done: stats.done, total: stats.scheduled_total},
        {headers});
    } catch {
      return empty(503);
    }
  };
}
