type Count = { done: number; total: number };

export type HabitDay =
  | { state: 'unknown' }
  | { state: 'unscheduled' }
  | ({ state: 'covered' } & Count);

export type RemindersHabits = {
  date: string;
  timeZone: string;
  lastSyncedAt: string;
  streak: number | null;
  days: ReadonlyMap<string, HabitDay>;
};

const unknownDay = { state: 'unknown' } as const;
const dayMs = 86_400_000;
const dateMs = (value: string) => Date.parse(value + 'T00:00:00Z');
const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value);
const exact = (value: Record<string, unknown>, keys: string[]) =>
  Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
const count = (value: unknown): value is number =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;

function dateKey(value: unknown): value is string {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const ms = dateMs(value);
  return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 10) === value;
}

// The owner-scoped server supplies the window and certifies coverage and freshness.
export function decodeRemindersHabits(value: unknown, today: string): RemindersHabits | null {
  if (!object(value) || !exact(value, ['schemaVersion', 'timeZone', 'lastSyncedAt', 'streak', 'days'])
      || value.schemaVersion !== 1 || !dateKey(today)
      || typeof value.timeZone !== 'string' || value.timeZone.length > 128
      || typeof value.lastSyncedAt !== 'string'
      || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$/.test(value.lastSyncedAt)
      || !dateKey(value.lastSyncedAt.slice(0, 10)) || !Number.isFinite(Date.parse(value.lastSyncedAt))
      || !(value.streak === null || count(value.streak))
      || !Array.isArray(value.days) || value.days.length > 365) return null;

  try {
    new Intl.DateTimeFormat('en', { timeZone: value.timeZone });
  } catch {
    return null;
  }

  const days = new Map<string, HabitDay>();
  const first = dateMs(today) - 364 * dayMs;

  for (const item of value.days) {
    if (!object(item) || !dateKey(item.date) || dateMs(item.date) < first
        || item.date > today || days.has(item.date)) return null;

    if ((item.state === 'unknown' || item.state === 'unscheduled') && exact(item, ['date', 'state'])) {
      days.set(item.date, { state: item.state });
    } else if (item.state === 'covered' && exact(item, ['date', 'state', 'done', 'total'])
        && count(item.done) && count(item.total) && item.total > 0 && item.total <= 4096
        && item.done <= item.total) {
      days.set(item.date, { state: 'covered', done: item.done, total: item.total });
    } else {
      return null;
    }
  }

  return { date: today, timeZone: value.timeZone, lastSyncedAt: value.lastSyncedAt, streak: value.streak, days };
}

export function habitDates(end: string, length: number): string[] {
  const first = dateMs(end) - (length - 1) * dayMs;
  return Array.from({ length }, (_, i) => new Date(first + i * dayMs).toISOString().slice(0, 10));
}

export function habitDay(projection: RemindersHabits | undefined, date: string): HabitDay {
  return projection?.days.get(date) ?? unknownDay;
}

export type HabitMarker = 'unknown' | 'unscheduled' | 'missed' | 'pending' | 1 | 2 | 3 | 4;

export function habitMarker(day: HabitDay, closed: boolean): HabitMarker {
  if (day.state !== 'covered') return day.state;
  if (day.done === 0) return closed ? 'missed' : 'pending';
  return day.done === day.total ? 4 : Math.ceil(3 * day.done / day.total) as 1 | 2 | 3;
}

export function habitPerformance(projection: RemindersHabits, length: number) {
  let done = 0;
  let total = 0;
  let completeDays = 0;
  let scheduledDays = 0;
  for (const date of habitDates(projection.date, length)) {
    const day = habitDay(projection, date);
    if (day.state === 'unknown') return null;
    if (day.state === 'covered') {
      done += day.done;
      total += day.total;
      completeDays += Number(day.done === day.total);
      scheduledDays++;
    }
  }

  return {
    completion: total ? done / total : null,
    consistency: scheduledDays ? completeDays / scheduledDays : null,
  };
}
