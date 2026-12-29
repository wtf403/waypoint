// Shared by the native widget and separately authorized browser projection.
// Until a trusted producer is configured, report unavailable rather than fabricating counts.
export const unavailableWidgetStats=Object.freeze({schemaVersion:1,kind:'waypoint.widget-stats',availability:'unavailable',
 observed_at:null,date:null,timezone:null,scheduled_total:null,done:null,streak_days:null,state:'unknown',synthetic:false});

export function validWidgetStats(stats) {
 const keys=Object.keys(unavailableWidgetStats);
 if(stats?.schemaVersion!==1 || stats.kind!=='waypoint.widget-stats' || stats.synthetic!==false ||
    !['ready','unavailable','stale'].includes(stats.availability) ||
    Object.keys(stats).length!==keys.length || !keys.every(key=>Object.hasOwn(stats,key)))return false;
 if(stats.availability==='ready' && (!Number.isSafeInteger(stats.done)||!Number.isSafeInteger(stats.scheduled_total)||
    stats.done<0||stats.done>stats.scheduled_total||stats.scheduled_total>4096))return false;
 return true;
}
