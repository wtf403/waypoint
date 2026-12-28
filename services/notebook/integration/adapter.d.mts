export const READ_SCOPE: 'https://www.googleapis.com/auth/notebook.readonly';
export const CALLBACK: 'https://waypoint.403.wtf/api/integrations/notebook/oauth/callback';
export type NotebookMetadata = { id: string; title: string | null; createdAt: string | null };
export type NotebookSource = {
  id: string; title: string | null; mimeType: string | null;
  state: 'ACTIVE' | 'PROCESSING' | 'FAILED' | 'DELETING' | null;
  createdAt: string | null; originalUrl: string | null;
};
export type SelectedNotebook = NotebookMetadata & {
  openUrl: string | null; sourceCount: number; sourceCountTruncated: boolean;
  sources: NotebookSource[];
};
export type NotebookStatus = { schemaVersion: 1; status: 'disconnected' | 'unavailable' };
export type NotebookSnapshot = NotebookStatus | {
  schemaVersion: 1; status: 'ready'; observedAt: string; expiresInMs: number;
  notebooks: SelectedNotebook[];
};
type Owner = { ownerId: string; sessionId: string };
type Selection = { id: string; openUrl?: string | null };
type Pending = Owner & { verifier: string; expiresAt: number; previousGrantId: string | null };
type Grant = { grantId: string; revision: number; scope: typeof READ_SCOPE; refreshToken: string; selected: Selection[] };
type Action = 'connect' | 'complete' | 'listCandidates' | 'select' | 'readSelected' | 'disconnect';
type Options<Context> = {
  enabled?: boolean;
  authorizeOwner: (context: Context, action: Action) => Promise<Owner | null>;
  pendingStore: {
    cancelOwner: (ownerId: string) => Promise<void>;
    put: (stateHash: string, record: Pending) => Promise<void>;
    consume: (stateHash: string, ownerId: string, sessionId: string, now: number) => Promise<Pending | null>;
  };
  vault: {
    get: (ownerId: string) => Promise<Grant | null>;
    replaceGrant: (ownerId: string, previousGrantId: string | null, grant: Grant) => Promise<boolean>;
    rotateRefresh: (ownerId: string, grantId: string, previous: string, next: string) => Promise<boolean>;
    // Increment revision atomically when replacing selection.
    replaceSelection: (ownerId: string, grantId: string, revision: number, selected: Selection[]) => Promise<boolean>;
    remove: (ownerId: string, grantId: string) => Promise<boolean>;
  };
  readProtected: (name: 'WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_ID' | 'WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_SECRET') => Promise<string | null>;
  transport?: typeof fetch;
  clock?: () => number;
};
export function createNotebookAdapter<Context = unknown>(options?: Options<Context>): {
  connect: (ctx: Context) => Promise<NotebookStatus | {schemaVersion: 1; status: 'consent-required'; authorizationUrl: string}>;
  complete: (ctx: Context, input: {state: string; code: string}) => Promise<NotebookStatus | {schemaVersion: 1; status: 'connected'}>;
  listCandidates: (ctx: Context) => Promise<NotebookStatus | {schemaVersion: 1; status: 'ready'; notebooks: NotebookMetadata[]; truncated: boolean}>;
  select: (ctx: Context, requested: Selection[]) => Promise<NotebookStatus | {schemaVersion: 1; status: 'selected'; count: number}>;
  readSelected: (ctx: Context) => Promise<NotebookSnapshot>;
  disconnect: (ctx: Context) => Promise<NotebookStatus>;
};
