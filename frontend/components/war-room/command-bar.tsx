import {useEffect,useState} from "react";
import type {AgentEvent} from "@/lib/types";
export default function CommandBar({events}:{events:AgentEvent[]}){
  const [seconds,tick]=useState(0);
  useEffect(()=>{
    const start=performance.now();
    const id=setInterval(()=>tick(Math.floor((performance.now()-start)/1000)),1000);
    return ()=>clearInterval(id);
  },[]);
  const stats=events.at(-1)?.stats;
  const active=new Set(events.map(e=>e.agent));
  if(active.has("judge"))for(const agent of active)if(agent!=="judge")active.delete(agent);
  if(active.size>1)active.delete("planner");
  if(events.at(-1)?.action==="verdict")active.clear();
  const counts={"Tool calls":stats?.tool_calls??events.filter(e=>e.action==="tool_call").length,"Pages read":stats?.pages_read??"—","Active agents":active.size,"Seconds":seconds};
  return <div className="stats">{Object.entries(counts).map(([label,n])=><div key={label}><small>{label}</small><strong key={n}>{n}</strong></div>)}</div>
}
