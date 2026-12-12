import {useState} from "react";
import type {WarRoom} from "@/lib/types";
import {Source,money} from "../ui/tag-badge";
export default function EvidenceBoard({items}:{items:WarRoom["evidence"]}){
  const [tab,set]=useState("Comps");
  const list=items.filter(e=>e.agent.toLowerCase().startsWith(tab.toLowerCase()));
  return <section className="panel">
    <h3>Evidence board</h3>
    <div className="switch">{["Comps","Defects","Market"].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>set(t)}>{t}</button>)}</div>
    {list.map((e,i)=><div key={i} className="entry">
      <div className="row"><strong>{e.claim}</strong><small className="tag">{money(e.value_impact)}</small></div>
      <blockquote>{e.quote}</blockquote>
      <div className="row">{e.judge_score==null?<small>Unscored</small>:<span aria-label={'Judge score '+e.judge_score+' of 3'} className="dots">{"●".repeat(e.judge_score)}{"○".repeat(3-e.judge_score)}</span>}<Source url={e.source_url}/></div>
    </div>)}
    {!list.length&&<p>No evidence returned for this category.</p>}
  </section>
}
