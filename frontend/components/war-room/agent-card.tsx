import {useEffect,useRef} from "react";
import {motion} from "framer-motion";
import {Compass, House, ScanSearch, ChartLine, ShieldAlert, Scale} from "lucide-react";
import type {Agent, AgentEvent} from "@/lib/types";
import {Source} from "../ui/tag-badge";

const roles={
  planner:["Planner","Sets the search strategy",Compass],
  comps_hunter:["Comps Hunter","Nearby closed sales",House],
  defects_hunter:["Defects Hunter","Property condition and risks",ScanSearch],
  market_hunter:["Market Hunter","Neighborhood price trends",ChartLine],
  redteam:["Red Team Appraiser","Challenges the homeowner’s evidence",ShieldAlert],
  judge:["Judge","Checks citations and weighs the case",Scale]
} as const;

export default function AgentCard({agent,feed,done}:{agent:Agent;feed:AgentEvent[];done:boolean}){
  const [name,role,Icon]=roles[agent];
  const log=useRef<HTMLDivElement>(null);
  useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight},[feed.length]);
  const action=feed.at(-1)?.action;
  const status=!action?"idle":done||action==="verdict"?"done":action==="tool_call"?"searching":action==="found"?"found":"thinking";
  return <section id={agent} className={'panel agent '+status}>
    <div className="row"><Icon/><strong>{name}</strong><small>{status}</small></div><div className="role">{role}</div>
    <div ref={log} className="feed">{!feed.length&&(agent==="judge"||agent==="redteam")&&<div className="waiting"><Icon/><small>{agent==="judge"?"Awaiting review":"Awaiting evidence"}</small></div>}{feed.map((e,i)=><motion.div key={i} initial={{opacity:0,y:4}} animate={{opacity:1,y:0}} transition={{duration:.2}} className={e.action}>
      {e.action==="tool_call"?"> ":e.action==="attack"?"ATTACK / ":e.action==="rebut"?"REBUT / ":""}{e.detail} {e.url&&<Source url={e.url}/>}
    </motion.div>)}</div>
  </section>
}
