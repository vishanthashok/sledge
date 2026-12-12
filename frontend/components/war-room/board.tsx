import type {AgentEvent,SledgeRequest} from "@/lib/types";
import type {Progress} from "@/lib/useSledgeStream";
import AgentCard from "./agent-card";
import Connectors from "./connectors";
import CommandBar from "./command-bar";

const steps={subject:"Finding your property",comps:"Pulling comps",math:"Checking the math",verify:"Verifying sources",draft:"Drafting your protest"};
export default function Board({req,events,progress}:{req:SledgeRequest; events:AgentEvent[]; progress?:Progress}){
  const quick=req.mode==="linear"||(!events.length&&progress);
  const current=Object.keys(steps).indexOf(progress?.step??"subject");
  const edge=events.filter(e=>["attack","rebut"].includes(e.action)).at(-1);
  const judging=events.some(e=>e.agent==="judge");
  return <article><small>{req.address||"Demo house "+req.demo}</small><h2>{quick?"Quick review":"War Room"}</h2>
    {quick?<div className="panel steps">{Object.values(steps).map((s,i)=><div key={s} className={i===current?"active":i<current?"green":""}>{i<current?"✓":"0"+(i+1)}　{s}{i===current&&<p>{progress?.message}</p>}</div>)}</div>:<>
      <CommandBar events={events}/>
      <div className="board">
        {(["planner","comps_hunter","defects_hunter","market_hunter","redteam","judge"] as const).map(agent=><AgentCard key={agent} agent={agent} feed={events.filter(e=>e.agent===agent)} done={agent!=="judge"&&(judging||(agent==="planner"&&events.some(e=>e.agent!=="planner")))}/>)}
        {edge&&<Connectors key={events.indexOf(edge)} event={edge}/>}
      </div></>}
  </article>
}
