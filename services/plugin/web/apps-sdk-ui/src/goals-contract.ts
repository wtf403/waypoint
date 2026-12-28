export type Milestone = {
  id: number;
  title: string;
  completionCriterion: string;
  done: boolean;
  dueDate: string | null;
};

export type Goal = {
  /** V1 did not validate date values; absence means unknown, not undated. */
  targetDate?: string | null;
  id: number;
  title: string;
  done: number;
  total: number;
  milestones: Milestone[] | null;
  next: Milestone | null;
};

export type GoalsData = {items: Goal[]; truncated: boolean};

const limit = 30;

function exact(value: unknown, keys: string[]): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}

const count = (value: unknown): value is number =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
const id = (value: unknown): value is number => count(value) && value > 0;
const text = (value: unknown, max: number): value is string =>
  typeof value === 'string' && value.length <= max;
const label = (value: unknown, max: number): value is string =>
  text(value, max) && value.trim().length > 0;

function date(value: unknown): value is string | null {
  if (value === null) return true;
  if (!text(value, 10) || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(value);
  return Number.isFinite(parsed.valueOf()) && parsed.toISOString().slice(0, 10) === value;
}

function readMilestone(value: unknown): Milestone | null {
  if (!exact(value, ['id', 'title', 'completionCriterion', 'done', 'dueDate']) ||
    !id(value.id) || !label(value.title, 120) || !label(value.completionCriterion, 160) ||
    typeof value.done !== 'boolean' || !date(value.dueDate)) return null;
  const {id: key, title, completionCriterion, done, dueDate} = value;
  return {id: key, title, completionCriterion, done, dueDate};
}

function readGoal(value: unknown, version: 1 | 2): Goal | null {
  if (!exact(value, ['id', 'title', 'status', 'targetDate', 'milestones']) ||
    !id(value.id) || !text(value.title, 4096) || value.status !== 'active' ||
    (value.targetDate !== null && !text(value.targetDate, 4096))) return null;

  const progress = value.milestones;
  const keys = ['done', 'total', 'percent'];
  if (version === 2) keys.push('items', 'nextId', 'canComplete');
  if (!exact(progress, keys) || !count(progress.done) || !count(progress.total) ||
    !count(progress.percent) || progress.done > progress.total || progress.percent > 100) return null;

  const summary = {id: value.id, title: value.title, done: progress.done, total: progress.total};
  if (version === 1) return {...summary, milestones: null, next: null};

  if (!label(value.title, 4096) || !date(value.targetDate) ||
    !Array.isArray(progress.items) || progress.items.length !== Math.min(limit, progress.total) ||
    (progress.nextId !== null && !id(progress.nextId)) || typeof progress.canComplete !== 'boolean') return null;

  const milestones: Milestone[] = [];
  const seen = new Set<number>();
  for (const item of progress.items) {
    const milestone = readMilestone(item);
    if (!milestone || seen.has(milestone.id)) return null;
    seen.add(milestone.id);
    milestones.push(milestone);
  }

  const next = milestones.find(milestone => !milestone.done) ?? null;
  const pending = progress.total - progress.done;
  const shownPending = milestones.filter(milestone => !milestone.done).length;
  if ((pending > 0 && !next) || (next?.id ?? null) !== progress.nextId ||
    (!next && progress.canComplete) || shownPending > pending ||
    milestones.length - shownPending > progress.done) return null;

  return {...summary, targetDate: value.targetDate, milestones, next};
}

export function decodeGoals(version: unknown, data: unknown): GoalsData | null {
  if ((version !== 1 && version !== 2) || !exact(data, ['items', 'truncated']) ||
    !Array.isArray(data.items) || data.items.length > limit || typeof data.truncated !== 'boolean') return null;

  const items: Goal[] = [];
  const seen = new Set<number>();
  for (const item of data.items) {
    const goal = readGoal(item, version);
    if (!goal || (version === 2 && seen.has(goal.id))) return null;
    seen.add(goal.id);
    items.push(goal);
  }
  return {items, truncated: data.truncated};
}
