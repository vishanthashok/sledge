import type {WarRoom} from "@/lib/types";
export default function VerdictCard({room}:{room:WarRoom}){
  const {verdict:v,stats:s}=room;
  const low=v.win_probability_low,high=v.win_probability_high;
  return <section className="panel">
    <small>Judge’s verdict</small>
    <h2>{low}–{high}% chance of a reduction</h2>
    <div className="band"><i style={{left:low+"%",right:100-high+"%"}}/></div>
    <p>{v.reasoning}</p>
    <details><summary>Kept comparables</summary>{v.kept_comp_addresses.map(c=><p key={c}>{c}</p>)}</details>
    <div className="totals">{s.agents} agents. {s.tool_calls} tool calls. {s.pages_read} pages read. {s.seconds} seconds.</div>
  </section>
}
