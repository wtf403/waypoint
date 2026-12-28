export type HealthMetric = 'sleep' | 'recovery' | 'strain' | 'hrv';

type UnavailableReading = { state: 'missing' | 'pending' | 'disconnected' };
type ReportedReading = {
  state: 'reported';
  value: number;
  source: 'WHOOP' | 'Noop' | 'Apple Health';
  measurement: { kind: 'time'; at: string } | { kind: 'day'; day: string };
};

export type HealthReadingByMetric = {
  sleep: UnavailableReading | (ReportedReading & {
    window: 'Main sleep';
    // Distinct Noop sleep_performance score, never infer from duration or a guessed sleep target.
    performance?: {value: number; source: 'Noop'; day: string};
  });
  recovery: UnavailableReading | ReportedReading;
  strain: UnavailableReading | (ReportedReading & { scaleMax: 21 | 100 });
  hrv: UnavailableReading | (ReportedReading & {
    method: 'SDNN' | 'RMSSD';
    window: 'Daily mean' | 'Main sleep';
  });
};
export type HealthDay = { day: string; readings: HealthReadingByMetric };
export type HealthObservation = {
  metric: 'restingHr' | 'respiration' | 'skinTempDeviation';
  value: number;
  source: 'Noop';
  day: string;
  window: 'Main sleep' | 'Daily baseline';
};
// This is a display contract for verified hourly aggregates, not a request to
// export raw HR/sensor samples. Currently used only by the fictional preview.
export type HealthHeartRateTrend = {
  source: 'Noop'; kind: 'hourly-mean-heart-rate';
  from: string; toExclusive: string;
  points: readonly {at: string; bpm: number | null}[];
};

const missing = { state: 'missing' } as const;
const pending = { state: 'pending' } as const;
const sleep = (day: string, value: number, performance?: number): HealthReadingByMetric['sleep'] => ({
  state: 'reported', source: 'Noop', value, window: 'Main sleep',
  measurement: { kind: 'day', day },
  ...(performance===undefined?{}:{performance:{source:'Noop' as const, value:performance,day}}),
});
const recovery = (day: string, value: number): HealthReadingByMetric['recovery'] => ({
  state: 'reported', source: 'Noop', value, measurement: { kind: 'day', day },
});
const strain = (day: string, value: number): HealthReadingByMetric['strain'] => ({
  state: 'reported', source: 'Noop', value, scaleMax: 100,
  measurement: { kind: 'day', day },
});
const hrv = (day: string, value: number): HealthReadingByMetric['hrv'] => ({
  state: 'reported', source: 'Noop', value, method: 'RMSSD', window: 'Main sleep',
  measurement: { kind: 'day', day },
});

export const disconnectedReadings: HealthReadingByMetric = {
  sleep: { state: 'disconnected' }, recovery: { state: 'disconnected' },
  strain: { state: 'disconnected' }, hrv: { state: 'disconnected' },
};

const recentDay = '2042-05-14';
export const fictionalHealthExample: {
  synthetic: true;
  timeZone: 'UTC';
  latest: HealthDay;
  history: readonly HealthDay[];
  observations: readonly HealthObservation[];
  heartRate: HealthHeartRateTrend;
} = {
  synthetic: true,
  timeZone: 'UTC',
  latest: {
    day: recentDay,
    readings: {
      sleep: sleep(recentDay, 444, 84), recovery: recovery(recentDay, 78),
      strain: strain(recentDay, 61), hrv: hrv(recentDay, 46),
    },
  },
  history: [
    { day: '2042-05-13', readings: {sleep:sleep('2042-05-13',415),recovery:recovery('2042-05-13',64),strain:strain('2042-05-13',0),hrv:hrv('2042-05-13',38)} },
    { day: '2042-05-12', readings: {sleep:sleep('2042-05-12',438),recovery:recovery('2042-05-12',71),strain:strain('2042-05-12',54),hrv:missing} },
    { day: '2042-05-11', readings: {sleep:sleep('2042-05-11',449),recovery:recovery('2042-05-11',76),strain:strain('2042-05-11',38),hrv:missing} },
    { day: '2042-05-10', readings: {sleep:missing,recovery:missing,strain:missing,hrv:missing} },
    { day: '2042-05-09', readings: {sleep:sleep('2042-05-09',401),recovery:recovery('2042-05-09',54),strain:pending,hrv:missing} },
    { day: '2042-05-08', readings: {sleep:sleep('2042-05-08',424),recovery:recovery('2042-05-08',68),strain:strain('2042-05-08',47),hrv:missing} },
  ],
  observations: [
    {metric:'restingHr',value:56,source:'Noop',day:recentDay,window:'Main sleep'},
    {metric:'respiration',value:15.2,source:'Noop',day:recentDay,window:'Main sleep'},
    {metric:'skinTempDeviation',value:0.2,source:'Noop',day:recentDay,window:'Daily baseline'},
  ],
  heartRate: {
    source:'Noop',kind:'hourly-mean-heart-rate',from:`${recentDay}T06:00:00Z`,toExclusive:`${recentDay}T18:00:00Z`,
    // The gap is deliberate. Neither missing hour is rendered as zero or bridged.
    points:[55,59,73,84,null,79,97,110,88,71,null,66].map((bpm,i)=>({at:`${recentDay}T${String(6+i).padStart(2,'0')}:00:00Z`,bpm})),
  },
};
