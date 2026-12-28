import {lifeAreas,lifeRadarModel,type LifeReview} from './goals-life';
import {dayLabel} from './goals-review';
const center=150,radius=108;
const point=(i:number,scale:number)=>[center+radius*scale*Math.sin(i*Math.PI/6),center-radius*scale*Math.cos(i*Math.PI/6)] as const;
const points=(scale:number)=>lifeAreas.map((_,i)=>point(i,scale).join(',')).join(' ');
export function GoalLifeWheel({review}:{review:LifeReview|null}){
 const {values,complete,adjacent}=lifeRadarModel(review);
 return <section className="goal-life-wheel" aria-label="Self-rated life areas">
  <div className="goal-life-heading"><h2>Life areas</h2>{review&&<time dateTime={review.date} className="text-secondary text-xs">{dayLabel(review.date)}</time>}</div>
  <figure><svg viewBox="0 0 300 300" aria-hidden="true" className="goal-life-chart">
   {[.2,.4,.6,.8,1].map(t=><polygon key={t} points={points(t)} className="goal-life-ring"/>)}
   {lifeAreas.map(([id,label],i)=>{const [x,y]=point(i,1),[tx,ty]=point(i,1.17);return <g key={id}><line x1={center} y1={center} x2={x} y2={y} className="goal-life-ring"/><text x={tx} y={ty+3} textAnchor="middle">{label}</text></g>})}
   {complete?<polygon points={values.map((v,i)=>point(i,v!/10).join(',')).join(' ')} className="goal-life-score"/>:values.map((v,i)=>adjacent[i]?<line key={i} x1={point(i,v!/10)[0]} y1={point(i,v!/10)[1]} x2={point((i+1)%12,values[(i+1)%12]!/10)[0]} y2={point((i+1)%12,values[(i+1)%12]!/10)[1]} className="goal-life-score"/>:null)}
   {values.map((v,i)=>v===null?null:<circle key={i} cx={point(i,v/10)[0]} cy={point(i,v/10)[1]} r="3.5" className="goal-life-point"/>)}
  </svg><figcaption className="text-secondary text-xs">{review?'Self-rating · 1–10':'No life-area review yet'}</figcaption></figure>
  <ul className="sr-only">{lifeAreas.map(([id,label],i)=><li key={id}>{label}: {values[i]===null?'Not rated':values[i]+' of 10'}</li>)}</ul>
 </section>;
}
