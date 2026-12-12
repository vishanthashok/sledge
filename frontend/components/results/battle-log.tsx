import type {WarRoom} from "@/lib/types";
import {Source} from "../ui/tag-badge";
export default function BattleLog({items}:{items:WarRoom["attacks"]}){
  return <section className="panel"><h3>Battle log</h3>{items.length===0?<p className="muted">No formal red-team attacks were lodged against the surviving evidence in this case.</p>:items.map((a,i)=><div className="entry" key={i}>
    <strong>{a.target_claim}</strong>
    <p className="attack">Attack · {a.attack}</p>
    <p className={a.conceded?"amber":"green"}><small>{a.conceded?"Conceded":"Defended"}</small>　{a.rebuttal}</p>
    <Source url={a.source_url}/>
  </div>)}</section>
}
