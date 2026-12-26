/** Local display contract only. No health data source, credential, or transport. */
export const healthMetrics = ['sleep', 'recovery', 'strain', 'hrv'] as const;
export type HealthMetric = typeof healthMetrics[number];
export type UnavailableReading = {
  readonly state: 'missing' | 'pending' | 'disconnected' | 'not_requested';
};
type Measurement = { readonly kind: 'time'; readonly at: string } |
  { readonly kind: 'day'; readonly day: string };
type FictionalSource = 'Example wearable A' | 'Example wearable B' | 'Example app C';
type ReportedReading<U extends string> = {
  readonly state: 'reported';
  readonly value: number;
  readonly unit: U;
  readonly source: FictionalSource;
  readonly measurement: Measurement;
};
export type HealthReadingByMetric = {
  readonly sleep: UnavailableReading | (ReportedReading<'min'> & { readonly window: 'Main sleep' });
  readonly recovery: UnavailableReading | ReportedReading<'percent'>;
  readonly strain: UnavailableReading | (ReportedReading<'score'> & { readonly scaleMax: 21 | 100 });
  readonly hrv: UnavailableReading | (ReportedReading<'ms'> & {
    readonly method: 'SDNN' | 'RMSSD'; readonly window: 'Daily mean' | 'Main sleep'
  });
};
export type HealthDay = { readonly day: string; readonly readings: HealthReadingByMetric };

/**
 * A future authorized aggregate query is limited to explicitly requested
 * metrics and one short day range. This validation is not user consent.
 * Any real provider capability, scope, permission and display-safe source
 * provenance must be independently verified by a separately reviewed host
 * before a read can occur. No such adapter or connection is present here.
 */
export type HealthReadScope = {
  readonly metrics: readonly HealthMetric[];
  readonly fromDay: string;
  readonly toDay: string;
  readonly timeZone: string;
};
const MAX_DAYS = 7;
type Plain = Record<string, unknown>;
function record(value: unknown, keys: readonly string[]): Plain | null {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return null;
  if (Object.getPrototypeOf(value) !== Object.prototype && Object.getPrototypeOf(value) !== null) return null;
  const descriptors = Object.getOwnPropertyDescriptors(value);
  const own = Reflect.ownKeys(descriptors);
  if (own.length !== keys.length || own.some(key => typeof key !== 'string' || !keys.includes(key) ||
      !Object.hasOwn(descriptors[key], 'value') || !descriptors[key].enumerable)) return null;
  const snapshot: Plain = Object.create(null);
  for (const key of keys) snapshot[key] = descriptors[key].value;
  return snapshot;
}
function arrayData(value: unknown, max: number): readonly unknown[] | null {
  if (!Array.isArray(value) || Object.getPrototypeOf(value) !== Array.prototype) return null;
  const descriptors = Object.getOwnPropertyDescriptors(value) as unknown as Record<string, PropertyDescriptor>;
  const length = descriptors['length']?.value;
  if (!Number.isInteger(length) || length < 0 || length > max || Reflect.ownKeys(descriptors).length !== length + 1) return null;
  const out: unknown[] = [];
  for (let i = 0; i < length; i++) {
    const item = descriptors[String(i)];
    if (!item || !Object.hasOwn(item, 'value') || !item.enumerable) return null;
    out.push(item.value);
  }
  return out;
}
function dayMillis(value: unknown): number | null {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const t = Date.parse(value + 'T00:00:00Z');
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10) === value ? t : null;
}
export function parseHealthReadScope(value: unknown): HealthReadScope | null {
  try {
    const r = record(value, ['metrics','fromDay','toDay','timeZone']);
    if (!r) return null;
    const metrics = arrayData(r.metrics, healthMetrics.length);
    if (!metrics?.length || metrics.some(m => typeof m !== 'string' || !healthMetrics.includes(m as HealthMetric)) ||
        new Set(metrics).size !== metrics.length) return null;
    const from = dayMillis(r.fromDay), to = dayMillis(r.toDay);
    if (from === null || to === null || to < from || (to - from) / 86400000 >= MAX_DAYS ||
        typeof r.timeZone !== 'string' || r.timeZone.length > 64 || !/^[A-Za-z0-9_+/-]+$/.test(r.timeZone)) return null;
    try { new Intl.DateTimeFormat('en', {timeZone: r.timeZone}); } catch { return null; }
    return Object.freeze({
      metrics: Object.freeze([...metrics] as HealthMetric[]),
      fromDay: r.fromDay as string,
      toDay: r.toDay as string,
      timeZone: r.timeZone,
    });
  } catch { return null; }
}

/**
 * Future transport shape, deliberately not accepted by the local Health tab.
 * Only requested daily aggregates, typed units and display-safe provenance.
 * Never send raw health samples, account/member IDs, tokens, location or
 * unrelated metrics. A valid object cannot establish provider authorization.
 */
type AuthorizedReported<U extends string> = Omit<ReportedReading<U>, 'source'> & {
  readonly source: string; // approved, display-safe provider label only
};
export type AuthorizedHealthReadingByMetric = {
  readonly sleep: UnavailableReading | (AuthorizedReported<'min'> & { readonly window: 'Main sleep' });
  readonly recovery: UnavailableReading | AuthorizedReported<'percent'>;
  readonly strain: UnavailableReading | (AuthorizedReported<'score'> & { readonly scaleMax: number });
  readonly hrv: UnavailableReading | (AuthorizedReported<'ms'> & {
    readonly method: 'SDNN' | 'RMSSD'; readonly window: 'Daily mean' | 'Main sleep'
  });
};
export type AuthorizedHealthAggregateContract = {
  readonly kind: 'authorized-aggregate';
  readonly request: HealthReadScope;
  /** A missing unrequested metric is not a zero and must not be fetched automatically. */
  readonly days: readonly {
    readonly day: string;
    readonly readings: Readonly<Partial<AuthorizedHealthReadingByMetric>>;
  }[];
};

export type FictionalHealthSnapshot = {
  readonly kind: 'fictional';
  readonly connected: false;
  readonly synthetic: true;
  readonly timeZone: 'UTC';
  readonly scope: HealthReadScope;
  readonly latest: HealthDay;
  readonly history: readonly HealthDay[];
};
export type DisconnectedHealthView = {
  readonly kind: 'disconnected';
  readonly connected: false;
  readonly reason: 'provider-not-verified';
  readonly readings: HealthReadingByMetric;
};
const disabled: UnavailableReading = Object.freeze({state:'disconnected'});
export const disconnectedHealth: DisconnectedHealthView = Object.freeze({
  kind:'disconnected', connected:false, reason:'provider-not-verified',
  readings:Object.freeze({sleep:disabled,recovery:disabled,strain:disabled,hrv:disabled}),
});
export type HealthDisplayView = DisconnectedHealthView | FictionalHealthSnapshot;

function measurement(value: unknown, day: string): Measurement | null {
  const d = record(value, ['kind','day']);
  if (d && d.kind === 'day' && d.day === day) return Object.freeze({kind:'day',day});
  const t = record(value, ['kind','at']);
  if (!t || t.kind !== 'time' || typeof t.at !== 'string' ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(t.at) || t.at.slice(0,10) !== day) return null;
  const ms = Date.parse(t.at);
  if (!Number.isFinite(ms) || new Date(ms).toISOString().replace('.000Z','Z') !== t.at) return null;
  return Object.freeze({kind:'time',at:t.at});
}
const fictionalSources: readonly FictionalSource[] = ['Example wearable A','Example wearable B','Example app C'];
function reading(metric: HealthMetric, raw: unknown, day: string): HealthReadingByMetric[HealthMetric] | null {
  const unavailable = record(raw, ['state']);
  if (unavailable && (unavailable.state === 'pending' || unavailable.state === 'missing')) {
    return Object.freeze({state:unavailable.state});
  }
  const extras = metric === 'sleep' ? ['window'] : metric === 'strain' ? ['scaleMax'] :
    metric === 'hrv' ? ['method','window'] : [];
  const r = record(raw, ['state','unit','value','source','measurement',...extras]);
  if (!r || r.state !== 'reported' || typeof r.value !== 'number' || !Number.isFinite(r.value) || r.value < 0 ||
      typeof r.source !== 'string' || !fictionalSources.includes(r.source as FictionalSource)) return null;
  const m = measurement(r.measurement, day);
  if (!m) return null;
  const base = {state:'reported' as const, value:r.value, source:r.source as FictionalSource, measurement:m};
  if (metric === 'sleep' && r.unit === 'min' && r.window === 'Main sleep' && Number.isInteger(r.value) && r.value <= 1440)
    return Object.freeze({...base, unit:'min', window:'Main sleep'});
  if (metric === 'recovery' && r.unit === 'percent' && r.value <= 100)
    return Object.freeze({...base, unit:'percent'});
  if (metric === 'strain' && r.unit === 'score' && (r.scaleMax === 21 || r.scaleMax === 100) && r.value <= r.scaleMax)
    return Object.freeze({...base, unit:'score', scaleMax:r.scaleMax});
  if (metric === 'hrv' && r.unit === 'ms' && (r.method === 'SDNN' || r.method === 'RMSSD') &&
      (r.window === 'Daily mean' || r.window === 'Main sleep'))
    return Object.freeze({...base, unit:'ms', method:r.method, window:r.window});
  return null;
}
function dayFixture(value: unknown): HealthDay | null {
  const d = record(value, ['day','readings']);
  if (!d || typeof d.day !== 'string' || !d.day.startsWith('2042-') || dayMillis(d.day) === null) return null;
  const rows = record(d.readings, healthMetrics);
  if (!rows) return null;
  const out: Partial<Record<HealthMetric, HealthReadingByMetric[HealthMetric]>> = {};
  for (const metric of healthMetrics) {
    const data = reading(metric, rows[metric], d.day);
    if (!data) return null;
    out[metric] = data;
  }
  return Object.freeze({day:d.day,readings:Object.freeze(out) as HealthReadingByMetric});
}
/** Only the local, clearly fictional example is accepted by the current UI. */
export function parseFictionalHealthExample(value: unknown): FictionalHealthSnapshot | null {
  try {
    const d = record(value, ['kind','connected','synthetic','timeZone','scope','latest','history']);
    if (!d || d.kind !== 'fictional' || d.connected !== false || d.synthetic !== true || d.timeZone !== 'UTC') return null;
    const scope = parseHealthReadScope(d.scope);
    const latest = dayFixture(d.latest);
    const rawHistory = arrayData(d.history, MAX_DAYS-1);
    if (!scope || scope.timeZone !== 'UTC' || scope.metrics.length !== healthMetrics.length ||
        !latest || latest.day !== scope.toDay || !rawHistory) return null;
    const history: HealthDay[] = [];
    let cursor = dayMillis(latest.day)!;
    for (const raw of rawHistory) {
      const day = dayFixture(raw);
      cursor -= 86400000;
      if (!day || dayMillis(day.day) !== cursor) return null;
      history.push(day);
    }
    if (history.length !== MAX_DAYS-1 || history.at(-1)?.day !== scope.fromDay) return null;
    return Object.freeze({kind:'fictional',connected:false,synthetic:true,timeZone:'UTC',scope,latest,history:Object.freeze(history)});
  } catch { return null; }
}
/** Invalid or absent examples always fall back to disconnected state. */
export function localHealthView(showExample: boolean, fictional: FictionalHealthSnapshot | null): HealthDisplayView {
  return showExample && fictional ? fictional : disconnectedHealth;
}
