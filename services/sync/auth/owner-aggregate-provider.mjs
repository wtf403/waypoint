import {lstat, realpath} from 'node:fs/promises';
import {createConnection} from 'node:net';
import {OWNER_AGGREGATE_SCOPE} from './owner-aggregate.mjs';

const DIRECTORY = '/run/waypoint-owner-aggregate-provider';
const SOCKET = DIRECTORY + '/aggregate.sock';
const REQUEST = 'WAYPOINT_AGGREGATE_V1\n';
const RESPONSE_LIMIT = 1024;
const MAX_AGE_MS = 60_000;
const TIMEOUT_MS = 5000;
const unavailable = () => new Error('Owner aggregate provider unavailable');

async function socketIdentity(gid) {
  if (await realpath(DIRECTORY) !== DIRECTORY || await realpath(SOCKET) !== SOCKET) throw unavailable();
  const dir = await lstat(DIRECTORY, {bigint: true});
  const endpoint = await lstat(SOCKET, {bigint: true});
  if (!dir.isDirectory() || !endpoint.isSocket() || dir.uid !== 0n || endpoint.uid !== 0n ||
      dir.gid !== gid || endpoint.gid !== gid ||
      (dir.mode & 0o7777n) !== 0o750n || (endpoint.mode & 0o7777n) !== 0o660n) throw unavailable();
  return [dir.dev, dir.ino, dir.ctimeNs, endpoint.dev, endpoint.ino, endpoint.ctimeNs];
}

function receive(signal) {
  return new Promise((resolve, reject) => {
    const socket = createConnection({path: SOCKET, signal});
    const bytes = Buffer.alloc(RESPONSE_LIMIT);
    let length = 0;
    // The provider responds only after it receives write EOF.
    socket.once('connect', () => socket.end(REQUEST, 'ascii'));
    socket.on('data', chunk => {
      if (chunk.length > RESPONSE_LIMIT - length) {
        socket.destroy(unavailable());
        return;
      }
      chunk.copy(bytes, length);
      length += chunk.length;
    });
    socket.once('end', () => resolve(bytes.subarray(0, length)));
    socket.once('error', reject);
    socket.once('close', () => reject(unavailable()));
  });
}

function readCounts(bytes, ownerGithubId, grant) {
  const lineBytes = bytes.subarray(0, -1);
  if (bytes.at(-1) !== 10 || lineBytes.some(byte => byte < 32 || byte > 126)) throw unavailable();
  const line = lineBytes.toString('ascii');
  const reply = JSON.parse(line);
  const keys = ['schemaVersion', 'ownerGithubId', 'scope', 'done', 'total', 'observedAt', 'expiresAt'];
  if (!reply || Object.keys(reply).length !== keys.length || !keys.every(key => Object.hasOwn(reply, key)) ||
      JSON.stringify(reply) !== line || reply.schemaVersion !== 1 ||
      reply.ownerGithubId !== ownerGithubId || reply.scope !== OWNER_AGGREGATE_SCOPE) throw unavailable();
  const {done, total, observedAt, expiresAt} = reply;
  const now = Date.now();
  if (![done, total, observedAt, expiresAt].every(Number.isSafeInteger) ||
      done < 0 || total < done || total > 4096 || observedAt <= 0 || observedAt > now ||
      now - observedAt > MAX_AGE_MS || expiresAt <= now ||
      expiresAt - observedAt > MAX_AGE_MS || expiresAt > grant.expiresAt) throw unavailable();
  return {done, total, expiresAt};
}

export function createOwnerAggregateReader({ownerGithubId, providerGid}) {
  return async grant => {
    if (typeof ownerGithubId !== 'string' || !/^[1-9][0-9]{0,31}$/.test(ownerGithubId) ||
        !Number.isSafeInteger(providerGid) || providerGid < 1 || providerGid > 4294967294 ||
        grant?.active !== true || grant.scope !== OWNER_AGGREGATE_SCOPE ||
        !Number.isSafeInteger(grant.expiresAt) || grant.expiresAt <= Date.now()) throw unavailable();

    const deadline = performance.now() + TIMEOUT_MS;
    const signal = AbortSignal.timeout(TIMEOUT_MS);
    const checkDeadline = () => {
      if (signal.aborted || performance.now() >= deadline) throw unavailable();
    };
    let onTimeout;
    const expired = new Promise((_, reject) => {
      onTimeout = () => reject(unavailable());
      signal.addEventListener('abort', onTimeout, {once: true});
    });
    try {
      const gid = BigInt(providerGid);
      return await Promise.race([expired, (async () => {
        const before = await socketIdentity(gid);
        checkDeadline();
        const reply = await receive(signal);
        const after = await socketIdentity(gid);
        checkDeadline();
        if (before.some((part, index) => part !== after[index])) throw unavailable();
        return readCounts(reply, ownerGithubId, grant);
      })()]);
    } finally {
      signal.removeEventListener('abort', onTimeout);
    }
  };
}
