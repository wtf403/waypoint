import type {Goal} from './goals-contract';

// These are civil dates from the read contract, never viewer-local instants.
const monthFormat = new Intl.DateTimeFormat(undefined, {month: 'long', year: 'numeric', timeZone: 'UTC'});
const dayFormat = new Intl.DateTimeFormat(undefined, {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'});
const asUTC = (date: string) => new Date(date + 'T12:00:00Z');
const monthKey = (goal: Goal) => goal.targetDate === undefined ? 'unknown' :
  goal.targetDate === null ? 'undated' : goal.targetDate.slice(0, 7);

export const monthLabel = (value: string) => value === 'undated' ? 'No target date' :
  value === 'unknown' ? 'Date unavailable' : monthFormat.format(asUTC(value + '-01'));
export const dayLabel = (value: string) => dayFormat.format(asUTC(value));
export function reviewMonths(goals: Goal[]): string[] {
  return [...new Set(goals.map(monthKey))].sort();
}
export function selectReviewMonth(goals: Goal[], value: string): Goal[] {
  return value ? goals.filter(goal => monthKey(goal) === value) : goals;
}
