/**
 * Source-only, default-off review candidate for a dedicated owner/read-only,
 * opaque-reference-token resource server. Not imported by the template's
 * demo or production server. Never constructs an issuer or performs I/O
 * itself; deployment, authentic introspection and current-grant authority
 * are separately reviewed, service-specific responsibilities.
 */
import {
  OAuthError, OAuthErrorCode, oauthCustomProvider,
  type OAuthAuthInfo, type OAuthMetadata, type OAuthProvider,
} from "mcp-use/oauth";

export type OwnerReviewIdentity = {id: string};
type TrustedReviewDependencies = {
  introspect: (accessToken: string, signal: AbortSignal) => Promise<unknown>;
  currentEnrollment: (subject: string, signal: AbortSignal) => Promise<unknown>;
};
type ReviewPolicy = {
  resource: string;
  issuer: string;
  clientId: string;
  ownerGithubId: string;
  scope: string;
  referenceClaim: string;
  metadata: OAuthMetadata;
  /** Bound each injected dependency; no successful-result caching. */
  timeoutMs?: number;
};

const opaque = /^[A-Za-z0-9_-]{24,2048}$/;
const printable = /^[!-~]{1,512}$/;
const grantRef = /^[A-Za-z0-9_.:-]{1,128}$/;
const scopeToken = /^[\x21\x23-\x5b\x5d-\x7e]{1,128}$/;
const referenceKey = /^[a-z][a-z0-9_]{2,80}$/;
const reserved = new Set(["active","iss","aud","client_id","azp","sub","sid","scope","token_type","cnf","iat","exp","nbf"]);
const denied = () => new OAuthError(OAuthErrorCode.InvalidToken, "Authorization denied");
const unavailable = () => new OAuthError(OAuthErrorCode.ServerError, "Authorization service unavailable");

function exactUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.href === value &&
      !url.username && !url.password && !url.search && !url.hash;
  } catch { return false; }
}

/** Read plain bounded JSON-like records without invoking accessors. */
function record(value: unknown): Record<string, unknown> | null {
  if (typeof value !== "object" || !value || Array.isArray(value)) return null;
  try {
    const proto = Object.getPrototypeOf(value);
    if (proto !== Object.prototype && proto !== null) return null;
    const descriptors = Object.getOwnPropertyDescriptors(value);
    const keys = Reflect.ownKeys(descriptors);
    if (keys.length > 64) return null;
    const out: Record<string, unknown> = Object.create(null);
    for (const key of keys) {
      if (typeof key !== "string" || !Object.hasOwn(descriptors[key],"value") || !descriptors[key].enumerable) return null;
      out[key] = descriptors[key].value;
    }
    return out;
  } catch { return null; }
}
function oneAudience(value: unknown, resource: string): boolean {
  if (value === resource) return true;
  if (!Array.isArray(value)) return false;
  try {
    const fields = Object.getOwnPropertyDescriptors(value) as unknown as Record<string, PropertyDescriptor>;
    return Object.getPrototypeOf(value) === Array.prototype &&
      Reflect.ownKeys(fields).length === 2 && fields.length?.value === 1 &&
      !!fields["0"]?.enumerable && Object.hasOwn(fields["0"],"value") && fields["0"].value === resource;
  } catch { return false; }
}
const exact = (value: unknown, pattern: RegExp): value is string => typeof value === "string" && pattern.test(value);
const integer = (value: unknown): value is number => typeof value === "number" && Number.isSafeInteger(value);
const currentSeconds = () => Math.floor(Date.now()/1000);

/** Fail closed if disabled, misconfigured, unbound or dependencies do not respond. */
export function createOpaqueReviewProvider({
  enabled = false, policy, introspect, currentEnrollment,
}: TrustedReviewDependencies & {enabled?: boolean; policy: ReviewPolicy}): OAuthProvider<OwnerReviewIdentity> {
  if (enabled !== true) throw Error("Opaque resource review is disabled");
  if (!policy || !exactUrl(policy.resource) || !exactUrl(policy.issuer) ||
      !exact(policy.clientId, printable) ||
      !exact(policy.ownerGithubId, /^[1-9][0-9]{0,15}$/) ||
      !exact(policy.scope, scopeToken) || !exact(policy.referenceClaim, referenceKey) ||
      reserved.has(policy.referenceClaim) || policy.metadata?.issuer !== policy.issuer ||
      typeof introspect !== "function" || typeof currentEnrollment !== "function") {
    throw Error("Incomplete exact opaque resource review policy");
  }
  const timeoutMs = policy.timeoutMs ?? 3000;
  if (!Number.isSafeInteger(timeoutMs) || timeoutMs < 20 || timeoutMs > 5000) throw Error("Invalid review timeout");
  // Capture trusted owner configuration at construction. Publish the reviewed
  // issuer metadata verbatim: no invented registration endpoints or grants.
  const {resource,issuer,clientId,ownerGithubId,scope,referenceClaim} = policy;
  const metadata = structuredClone(policy.metadata);
  async function bounded(operation: (signal: AbortSignal) => Promise<unknown>): Promise<unknown> {
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const deadline = new Promise<never>((_, reject) => {
      timer = setTimeout(() => {abort.abort(); reject(unavailable());}, timeoutMs);
    });
    try { return await Promise.race([Promise.resolve().then(()=>operation(abort.signal)),deadline]); }
    catch { throw unavailable(); }
    finally { if (timer !== undefined) clearTimeout(timer); }
  }

  function map(info: OAuthAuthInfo) {
    const extra = record(info.extra);
    if (info.clientId !== clientId || info.resource?.href !== resource ||
        info.scopes?.length !== 1 || info.scopes[0] !== scope ||
        !integer(info.expiresAt) || info.expiresAt <= currentSeconds() ||
        !extra || !exact(extra.subject,printable) || !exact(extra.reference,grantRef)) throw denied();
    return {user:{id:extra.subject},payload:{reference:extra.reference},permissions:[scope]};
  }

  return oauthCustomProvider({
    resource,
    requiredScopes: [scope],
    scopesSupported: [scope],
    oauthMetadata: metadata,
    createTokenVerifier(resolvedResource) {
      if (resolvedResource.href !== resource) throw Error("Review resource binding mismatch");
      return {
        async verifyAccessToken(token) {
          if (!exact(token,opaque)) throw denied();
          const c = record(await bounded(signal=>introspect(token,signal)));
          const now = currentSeconds();
          if (!c || c.active !== true || c.iss !== issuer || !oneAudience(c.aud,resource) ||
              c.client_id !== clientId || c.azp !== clientId ||
              !exact(c.sub,printable) || !exact(c.sid,printable) || c.scope !== scope ||
              typeof c.token_type !== "string" || c.token_type.toLowerCase() !== "bearer" ||
              Object.hasOwn(c,"cnf") || !integer(c.iat) || !integer(c.exp) ||
              !(c.iat <= now && now < c.exp) || !(0 < c.exp-c.iat && c.exp-c.iat <= 300) ||
              (Object.hasOwn(c,"nbf") && (!integer(c.nbf) || c.nbf > now)) ||
              !exact(c[referenceClaim],grantRef)) throw denied();
          const subject = c.sub;
          const ref = c[referenceClaim];
          const grant = record(await bounded(signal=>currentEnrollment(subject,signal)));
          if (!grant || grant.active !== true || grant.githubId !== ownerGithubId ||
              grant.subject !== subject || grant.reference !== ref ||
              grant.clientId !== clientId || grant.resource !== resource ||
              grant.scope !== scope || !integer(grant.issuedAfter) ||
              c.iat <= grant.issuedAfter || c.exp <= currentSeconds()) throw denied();
          // AuthInfo.token is required by the SDK; never return it in mapper
          // identity, tool results, logs, or onward application requests.
          return {token,clientId,scopes:[scope],expiresAt:c.exp,
            resource:new URL(resource),extra:{subject,reference:ref}};
        },
      };
    },
    mapAuthInfo: map,
    setup(host) {
      if (host.resourceUrl.href !== resource || host.mixedAuth) {
        throw Error("Exact fully authenticated review resource required");
      }
    },
  });
}
