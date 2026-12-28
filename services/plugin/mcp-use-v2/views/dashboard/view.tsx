import "./view.css";
import { useState } from "react";
import { Badge } from "@openai/apps-sdk-ui/components/Badge";
import {useToolContext,type ViewConfig} from "mcp-use/react";
import {parsePreview,tabs} from "./contract.js";
export const viewConfig={displayModes:["inline","fullscreen"],preferredDisplayMode:"fullscreen"} satisfies ViewConfig;
export default function Dashboard(){
 const [selected,select]=useState<(typeof tabs)[number][0]>("today");
 const result=useToolContext<"life_os.open">();
 const verified=result.status!=="pending"&&result.status!=="error"&&parsePreview(result.toolOutput);
 const current=tabs.find(tab=>tab[0]===selected)??tabs[0];
 return <main className="demo-card"><p className="text-secondary text-xs mb-1">Local source preview · no linked providers</p>
 <h1 className="heading-xl mb-2">Waypoint</h1><p className="text-secondary text-sm">Your Home, Goals, Reminders, Calendar, Memory, Health and Learning dashboard. This preview never accesses real records.</p>
 <nav aria-label="Waypoint views" className="wp-tabs">{tabs.map(([id,label])=><button type="button" key={id} className="wp-tab" aria-pressed={selected===id} onClick={e=>{if(e.nativeEvent.isTrusted)select(id)}}>{label}</button>)}</nav>
 <section className="mt-4 rounded-2xl border border-subtle bg-surface p-4" aria-label={current[1]}><div className="flex justify-between gap-2 items-center"><h2 className="heading-md">{current[1]}</h2><span role="status"><Badge color="secondary">Disconnected</Badge></span></div>
 <p className="text-secondary text-sm mt-2">{current[2]}</p><p className="text-secondary text-xs mt-4">{verified?"Preview protocol ready; no provider data loaded.":"No authorized connection or verified preview result."}</p></section>
 </main>;
}
