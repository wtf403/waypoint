import {useState} from 'react';
import {ChevronDown, X} from '@openai/apps-sdk-ui/components/Icon';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {fictionalHealthExample} from './health-example';
import {localHealthView, type HealthMetric, type HealthReadingByMetric} from './health-contract';
import './health.css';

const metrics = [
  ['sleep', 'Sleep', 'Time asleep, assigned to the day you woke up.'],
  ['recovery', 'Recovery', 'A provider-reported recovery score on its own scale.'],
  ['strain', 'Strain', 'A provider-reported activity-load score on its own scale.'],
  ['hrv', 'HRV', 'Variation in the time between heartbeats.'],
] as const;

const unavailable = {
  disconnected: 'Not connected',
  missing: 'No reading',
  pending: 'Waiting for reading',
  not_requested: 'Not requested',
};

function formatReading(metric: HealthMetric, readings: HealthReadingByMetric, compact = false) {
  const reading = readings[metric];
  if (reading.state !== 'reported') return reading.state === 'pending' ? 'Pending' : '—';

  const value = reading.value;
  switch (metric) {
    case 'sleep': return compact ? `${Math.floor(value / 60)}h ${value % 60}m` : `${Math.floor(value / 60)} h ${value % 60} min`;
    case 'recovery': return `${value}%`;
    case 'strain': return readings.strain.state === 'reported'
      ? compact ? `${value}/${readings.strain.scaleMax}` : `${value} / ${readings.strain.scaleMax}` : '—';
    case 'hrv': return compact ? `${value}ms` : `${value} ms`;
  }
}

function accessibleReading(metric: HealthMetric, readings: HealthReadingByMetric) {
  const reading = readings[metric];
  return reading.state === 'reported' ? formatReading(metric, readings) : unavailable[reading.state];
}

function dayLabel(day: string, year = false) {
  return new Intl.DateTimeFormat(undefined, {
    month: 'short', day: 'numeric', ...(year ? {year: 'numeric'} : {}), timeZone: 'UTC',
  }).format(new Date(`${day}T00:00:00Z`));
}

function ReadingDetails({reading}: {reading: HealthReadingByMetric[HealthMetric]}) {
  if (reading.state !== 'reported') return <>{unavailable[reading.state]}</>;

  const {measurement, source} = reading;
  return <>
    {source}
    {'method' in reading && ` · ${reading.method}`}
    {'window' in reading && ` · ${reading.window}`}
    {' · '}
    {measurement.kind === 'time' ? (
      <time dateTime={measurement.at}>
        {new Intl.DateTimeFormat(undefined, {
          hour: 'numeric', minute: '2-digit', timeZone: 'UTC', timeZoneName: 'short',
        }).format(new Date(measurement.at))}
      </time>
    ) : <time dateTime={measurement.day}>{dayLabel(measurement.day)}</time>}
  </>;
}

function Caret() {
  return <ChevronDown className="wp-health-caret" aria-hidden="true" width={16} height={16}/>;
}

function SourceRows({readings, definitions=false, includeSources=true}: {readings: HealthReadingByMetric; definitions?: boolean; includeSources?: boolean}) {
  return <dl className="wp-health-source-rows">
    {metrics.map(([key, label, explanation]) => (
      <div key={key}>
        <dt>{label}</dt>
        <dd className="text-secondary">
          {includeSources && <ReadingDetails reading={readings[key]}/>}
          {definitions && <span className="wp-health-definition">{explanation}</span>}
        </dd>
      </div>
    ))}
  </dl>;
}

export function HealthTab() {
  const [showExample, setShowExample] = useState(false);
  const [showWeek, setShowWeek] = useState(false);
  const view = localHealthView(showExample, fictionalHealthExample);
  const example = view.kind === 'fictional' ? view : null;
  const readings = view.kind === 'fictional' ? view.latest.readings : view.readings;

  return (
    <section className="wp-health" aria-labelledby="health-title">
      <h2 id="health-title" className="sr-only">Health overview</h2>
      <div className="wp-health-context">
        {example ? <p className="text-secondary">
          <strong>Fictional example · Not your data</strong><br/>
          <time dateTime={example.latest.day}>{dayLabel(example.latest.day, true)}</time> · {example.timeZone}
        </p> : <p className="text-secondary"><strong>Not connected</strong></p>}
        <Button size="2xl" color="secondary" variant="ghost" className="wp-health-sample"
          aria-label={example ? 'Hide fictional example' : 'View sample (fictional example)'}
          disabled={!fictionalHealthExample} aria-pressed={Boolean(example)} onClick={e => {
            if (!e.nativeEvent.isTrusted) return;
            setShowExample(!example);
            setShowWeek(false);
          }}>
          {example ? <X width={18} height={18} aria-hidden="true"/> : 'View sample'}
        </Button>
      </div>
      <p className="wp-health-privacy text-secondary" role="status">
        {example
          ? 'Illustrative measurements from fictional sources only. No device or personal records are connected.'
          : 'No health provider has been verified. This tab does not read, save, or share your measurements.'}
      </p>
      <dl className="wp-health-metrics" aria-label={example ? 'Fictional latest readings' : 'Unavailable health readings'}>
        {metrics.map(([key, label]) => (
          <div key={key} className="wp-health-metric" data-state={readings[key].state}>
            <dt>{label}</dt>
            <dd>
              <span aria-hidden="true">{formatReading(key, readings, true)}</span>
              <span className="sr-only">{accessibleReading(key, readings)}</span>
            </dd>
          </div>
        ))}
      </dl>
      <div className="wp-health-sections">
        <details key={showExample ? 'example' : 'disconnected'} className="wp-health-disclosure">
          <summary><span>{example ? 'Sources & definitions' : 'What metrics mean'}</span><Caret/></summary>
          <SourceRows readings={readings} definitions includeSources={Boolean(example)}/>
        </details>
        {example && (
          <section aria-label="Fictional seven-day readings" className="wp-health-history">
            <Button size="2xl" className="wp-health-week-toggle" color="secondary" variant="ghost" pill={false}
              aria-label={showWeek ? 'Hide 7 days' : 'View 7 days'} aria-expanded={showWeek}
              aria-controls="health-week" onClick={e => {if (e.nativeEvent.isTrusted) setShowWeek(!showWeek);}}>
              <span>7-day readings</span><Caret/>
            </Button>
            <div id="health-week" hidden={!showWeek}>
              <div className="wp-health-week-columns text-secondary" aria-hidden="true">
                <span>Day</span><span>Sleep</span><span>Rec.</span><span>Strain</span><span>HRV</span><span/>
              </div>
              <ul aria-label="Fictional seven-day readings" className="wp-health-week">
                {[example.latest, ...example.history].map(({day, readings}) => (
                  <li key={day}>
                    <details className="wp-health-day">
                      <summary className="wp-health-week-columns" aria-label={
                        [dayLabel(day), ...metrics.map(([key,label]) => `${label}: ${accessibleReading(key, readings)}`)].join(', ')
                      }>
                        <time dateTime={day}>{dayLabel(day)}</time>
                        {metrics.map(([key]) => (
                          <span key={key} className={readings[key].state==='reported' ? '' : 'text-secondary'}>
                            {formatReading(key, readings, true)}
                          </span>
                        ))}
                        <Caret/>
                      </summary>
                      <SourceRows readings={readings}/>
                    </details>
                  </li>
                ))}
              </ul>
              <p className="wp-health-note text-secondary">— = no reading; zero is a reported value. Fictional scales and methods are not interchangeable; open a day for units and source.</p>
            </div>
          </section>
        )}
      </div>
    </section>
  );
}
