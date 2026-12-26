import {parseFictionalHealthExample, type HealthReadingByMetric} from './health-contract';
export type {HealthMetric, HealthReadingByMetric} from './health-contract';

const missing = { state: 'missing' } as const;
const pending = { state: 'pending' } as const;
const sleep = (day: string, value: number): HealthReadingByMetric['sleep'] => ({
  state: 'reported', source: 'Example wearable A', value, unit: 'min', window: 'Main sleep',
  measurement: { kind: 'time', at: `${day}T07:05:00Z` },
});
const recovery = (day: string, value: number): HealthReadingByMetric['recovery'] => ({
  state: 'reported', source: 'Example wearable A', value, unit: 'percent',
  measurement: { kind: 'time', at: `${day}T07:05:00Z` },
});
const strain = (day: string, value: number, scaleMax: 21 | 100): HealthReadingByMetric['strain'] => ({
  state: 'reported', source: scaleMax === 21 ? 'Example wearable A' : 'Example wearable B', value, unit: 'score', scaleMax,
  measurement: { kind: 'day', day },
});
const exampleHRV = (day: string, value: number): HealthReadingByMetric['hrv'] => ({
  state: 'reported', source: 'Example app C', value, unit: 'ms', method: 'SDNN', window: 'Daily mean',
  measurement: { kind: 'day', day },
});

const recentDay = '2042-05-14';
const rawFictionalExample = {
  kind: 'fictional',
  connected: false,
  synthetic: true,
  timeZone: 'UTC',
  scope: {metrics: ['sleep','recovery','strain','hrv'], fromDay:'2042-05-08', toDay:recentDay, timeZone:'UTC'},
  latest: {
    day: recentDay,
    readings: {
      sleep: sleep(recentDay, 432), recovery: recovery(recentDay, 72), strain: pending,
      hrv: {
        state: 'reported', source: 'Example wearable B', value: 46, unit: 'ms', method: 'RMSSD', window: 'Main sleep',
        measurement: { kind: 'time', at: '2042-05-14T07:05:00Z' },
      },
    },
  },
  history: [
    { day: '2042-05-13', readings: {
      sleep: sleep('2042-05-13', 415), recovery: recovery('2042-05-13', 64),
      strain: strain('2042-05-13', 0, 21), hrv: exampleHRV('2042-05-13', 38),
    } },
    { day: '2042-05-12', readings: {
      sleep: sleep('2042-05-12', 438), recovery: recovery('2042-05-12', 71),
      strain: strain('2042-05-12', 11.4, 21), hrv: missing,
    } },
    { day: '2042-05-11', readings: {
      sleep: sleep('2042-05-11', 449), recovery: recovery('2042-05-11', 76),
      strain: strain('2042-05-11', 38, 100), hrv: missing,
    } },
    { day: '2042-05-10', readings: { sleep: missing, recovery: missing, strain: missing, hrv: missing } },
    { day: '2042-05-09', readings: {
      sleep: sleep('2042-05-09', 401), recovery: recovery('2042-05-09', 54),
      strain: strain('2042-05-09', 12.6, 21), hrv: missing,
    } },
    { day: '2042-05-08', readings: {
      sleep: sleep('2042-05-08', 424), recovery: recovery('2042-05-08', 68),
      strain: strain('2042-05-08', 9.9, 21), hrv: missing,
    } },
  ],
};

// No externally supplied data is accepted. Invalid fixture remains disconnected.
export const fictionalHealthExample = parseFictionalHealthExample(rawFictionalExample);
