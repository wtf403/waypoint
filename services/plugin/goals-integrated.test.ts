import {expect, test} from 'bun:test';
import {reviewMonths, selectReviewMonth, monthLabel, dayLabel} from './web/apps-sdk-ui/src/goals-review';
import {decode} from './web/apps-sdk-ui/src/contracts';

const fictionalLabel = 'Fictional test fixture';
const milestone = {
  id: 21, title: fictionalLabel + ' milestone', completionCriterion: 'Record two observations',
  done: false, dueDate: '2028-02-29',
};
const summary = {done: 0, total: 1, percent: 0};
const details = {...summary, items: [milestone], nextId: 21, canComplete: false};
const goal = {id: 1, title: fictionalLabel + ' goal', status: 'active', targetDate: null};
const response = (schemaVersion: number, items: object[], truncated = false) => ({
  status: 'ready', schemaVersion, view: 'goals', day: '2026-12-25', timeZone: 'UTC',
  data: {items, truncated},
});
const goalsV2 = (milestones: object) => decode('goals', response(2, [{...goal, milestones}]));

test('disconnected produces a status and no data', () => {
  expect(decode('goals', {status: 'disconnected', view: 'goals'})).toEqual({
    status: 'disconnected', message: 'Goals aren’t connected.',
  });
});
test('connected empty is distinct from disconnected', () => {
  expect(decode('goals', response(2, [])).goals?.items).toEqual([]);
});
test('v1 supplies counts and no inferred next milestone', () => {
  expect(decode('goals', response(1, [{...goal, milestones: summary}])).goals?.items[0])
    .toEqual({id: 1, title: goal.title, done: 0, total: 1, milestones: null, next: null});
});
test('v2 supplies the authored next milestone and completion criterion', () => {
  expect(goalsV2(details).goals?.items[0].next).toEqual(milestone);
});
test('v2 permits zero milestones', () => {
  expect(goalsV2({...details, total: 0, items: [], nextId: null}).goals?.items[0].milestones).toEqual([]);
});
test('v2 permits a completed goal with no next milestone', () => {
  expect(goalsV2({...details, done: 1, percent: 100, items: [{...milestone, done: true}], nextId: null})
    .goals?.items[0].next).toBeNull();
});
test('v2 keeps server counts and includes the next milestone across a capped list', () => {
  const completed = Array.from({length: 29}, (_, index) => ({...milestone, id: index + 22, done: true}));
  const result = goalsV2({...details, done: 35, total: 37, percent: 95, items: [...completed, milestone]});
  expect(result.goals?.items[0].total).toBe(37);
  expect(result.goals?.items[0].next?.id).toBe(21);
});
test('write capability cannot become a widget action from a read response', () => {
  expect(goalsV2({...details, canComplete: true})).toEqual(goalsV2(details));
});
const invalid = [
  ['unknown property', {...details, privateNote: fictionalLabel}],
  ['blank completion criterion', {...details, items: [{...milestone, completionCriterion: ' '}]}],
  ['invalid calendar date', {...details, items: [{...milestone, dueDate: '2026-02-29'}]}],
  ['missing next ID', {...details, nextId: 123}],
  ['missing next for unfinished milestone', {...details, nextId: null}],
  ['later step supplied as next', {...details, total: 2, items: [milestone, {...milestone, id: 22}], nextId: 22}],
  ['duplicate milestone IDs', {...details, total: 2, items: [milestone, milestone]}],
  ['completed row contradicts counts', {...details, items: [{...milestone, done: true}], nextId: null}],
  ['write capability without a next milestone', {...details, total: 0, items: [], nextId: null, canComplete: true}],
  ['hidden next milestone', {...details, nextId: null, done: 30, total: 31,
    items: Array.from({length: 30}, (_, index) => ({...milestone, id: index + 1, done: true}))}],
] as const;
for (const [name, payload] of invalid) {
  test('rejects ' + name, () => expect(goalsV2(payload).status).toBe('unavailable'));
}
test('v1 rejects v2 fields', () => {
  expect(decode('goals', response(1, [{...goal, milestones: details}])).status).toBe('unavailable');
});
test('rejects duplicate goal IDs in v2', () => {
  const row = {...goal, milestones: details};
  expect(decode('goals', response(2, [row, row])).status).toBe('unavailable');
});
test('calendar v1 projection and version gate stay intact', () => {
  const calendar = {...response(1, []), view: 'calendar'};
  expect(decode('calendar', calendar).groups?.[0].title).toBe('Next 7 days');
  expect(decode('calendar', {...calendar, schemaVersion: 2}).status).toBe('unavailable');
});
test('legacy generic tasks fail closed under the stronger Reminders contract', () => {
  const group = {items: [], truncated: false};
  const tasks = {...response(1, []), view: 'tasks', data: {overdue: group, today: group, upcoming: group, inbox: group}};
  expect(decode('tasks', tasks).status).toBe('unavailable');
  expect(decode('tasks', {...tasks, schemaVersion: 2}).status).toBe('unavailable');
});

test('monthly review uses authored dates, never inferred milestone dates or life areas', () => {
  const rows = ['2027-02-28', null, '2026-12-31', '2027-02-01'].map((targetDate,index) =>
    ({...goal, id:index+1, targetDate, milestones:details}));
  const all = decode('goals', response(2, rows)).goals!.items;
  expect(reviewMonths(all)).toEqual(['2026-12','2027-02','undated']);
  expect(selectReviewMonth(all, '2027-02').map(item => item.id)).toEqual([1,4]);
  expect(selectReviewMonth(all, 'undated').map(item => item.id)).toEqual([2]);
  expect(selectReviewMonth(all, '')).toBe(all);
  expect(monthLabel('undated')).toBe('No target date');
  expect(dayLabel('2028-02-29')).toMatch(/29/);
});
test('legacy unverifiable target text never appears as a dated or undated fact', () => {
  const all = decode('goals', response(1, [{...goal, targetDate:'unknown', milestones:summary}])).goals!.items;
  expect(reviewMonths(all)).toEqual(['unknown']);
  expect(selectReviewMonth(all, 'undated')).toHaveLength(0);
  expect(monthLabel('unknown')).toBe('Date unavailable');
});
