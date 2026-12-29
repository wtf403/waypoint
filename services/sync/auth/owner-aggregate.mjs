import {constants} from 'node:fs';
import {lstat,open,realpath} from 'node:fs/promises';
import {validWidgetStats} from './widget-projection.mjs';

const ORIGIN = 'https://waypoint.403.wtf';
export const OWNER_AGGREGATE_PATH = '/owner/home/aggregate';
export const OWNER_AGGREGATE_SCOPE = 'waypoint.browser.home.aggregate.read';
const headers = {'cache-control': 'private, no-store', 'x-content-type-options': 'nosniff'};
const empty = (status, extra) => new Response(null, {status, headers: {...headers, ...extra}});
const identifier = value => typeof value === 'string' && /^[!-~]{1,256}$/.test(value);

const APPROVAL_DIRECTORY = '/etc/waypoint-owner-aggregate';
const APPROVAL_FILE = APPROVAL_DIRECTORY + '/approval.json';
const MAX_APPROVAL_BYTES = 4096;

// The service manager enables the route separately. Each authorization opens
// the current operator-owned approval; deletion or atomic replacement revokes
// it without a restart. There is no request-controlled path or stored cookie.
export async function readOwnerAggregatePolicy(ownerGithubId) {
  try {
    if (await realpath(APPROVAL_DIRECTORY) !== APPROVAL_DIRECTORY) return null;
    const directory = await lstat(APPROVAL_DIRECTORY);
    if (!directory.isDirectory() || directory.uid !== 0 || (directory.mode & 0o027) !== 0) return null;
    const file = await open(APPROVAL_FILE, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    try {
      const stat = await file.stat();
      if (!stat.isFile() || stat.uid !== 0 || stat.nlink !== 1 || (stat.mode & 0o137) !== 0 ||
          stat.size < 1 || stat.size > MAX_APPROVAL_BYTES) return null;
      const bytes = Buffer.alloc(MAX_APPROVAL_BYTES + 1);
      const {bytesRead} = await file.read(bytes, 0, bytes.length, 0);
      if (bytesRead !== stat.size) return null;
      const current = await lstat(APPROVAL_FILE);
      if (current.dev !== stat.dev || current.ino !== stat.ino ||
          current.ctimeMs !== stat.ctimeMs || current.size !== stat.size) return null;
      const approval = JSON.parse(bytes.subarray(0, bytesRead).toString('utf8'));
      const keys = ['schemaVersion', 'ownerGithubId', 'scope', 'expiresAt'];
      const now = Date.now();
      if (!approval || Object.keys(approval).length !== keys.length ||
          !keys.every(key => Object.hasOwn(approval, key)) || approval.schemaVersion !== 1 ||
          approval.ownerGithubId !== ownerGithubId || approval.scope !== OWNER_AGGREGATE_SCOPE ||
          !Number.isSafeInteger(approval.expiresAt) || approval.expiresAt <= now ||
          approval.expiresAt - now > 24 * 60 * 60 * 1000) return null;
      return {expiresAt: approval.expiresAt, version: [stat.dev, stat.ino, stat.ctimeMs, approval.expiresAt].join(':')};
    } finally {
      await file.close();
    }
  } catch {
    return null;
  }
}

export function createOwnerAggregateAuthority({issuer, ownerGithubId}) {
  if (typeof issuer?.resolveOwnerSubject !== 'function' ||
      typeof ownerGithubId !== 'string' || !/^[1-9][0-9]{0,31}$/.test(ownerGithubId)) {
    throw new Error('Owner aggregate authority dependencies required');
  }
  return async subject => {
    if (subject.scope !== OWNER_AGGREGATE_SCOPE ||
        await issuer.resolveOwnerSubject() !== subject.ownerId) return null;
    const policy = await readOwnerAggregatePolicy(ownerGithubId);
    return policy && {...policy, ...subject, active: true};
  };
}

// The HTTP adapter must supply the single, validated raw Host, the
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
  async function currentGrant(subject) {
    const grant = await authorize(subject);
    return grant?.active === true && grant.ownerId === subject.ownerId &&
      grant.sessionId === subject.sessionId && grant.scope === subject.scope &&
      typeof grant.version === 'string' && Number.isSafeInteger(grant.expiresAt) &&
      grant.expiresAt > Date.now() ? grant : null;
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
      const grant = subject && await currentGrant(subject);
      if (!grant) return empty(403);
      const stats = await readStats();
      if (!validWidgetStats(stats) || stats.availability !== 'ready') return empty(503);
      const current = await principal(request);
      if (!current || current.ownerId !== subject.ownerId ||
          current.sessionId !== subject.sessionId) return empty(403);
      const latest = await currentGrant(current);
      if (!latest || latest.version !== grant.version) return empty(403);
      return Response.json({schemaVersion: 1, done: stats.done, total: stats.scheduled_total},
        {headers});
    } catch {
      return empty(503);
    }
  };
}
