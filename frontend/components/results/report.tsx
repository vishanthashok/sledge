import type {SledgeResult} from "@/lib/types";
import FileItWizard from "../FileItWizard";
import SavingsHero from "./savings-hero";
import VerdictCard from "./verdict-card";
import EvidenceBoard from "./evidence-board";
import BattleLog from "./battle-log";
import CompTable from "./comp-table";
import ProtestDoc from "./protest-doc";
import {money,Source,TagBadge} from "../ui/tag-badge";
export default function Report({result:r}:{result:SledgeResult}){
  const {war_room:w,protest:p,analysis:a,subject:{address,property_id,...facts}}=r;
  return <article className="report">
    <small>Case report</small><h2>{address}</h2>
    <SavingsHero a={a}/>
    <a className="filing-link" href="#file-your-protest">Prepare filing packet →</a>
    {w&&<><VerdictCard room={w}/><div className="split"><EvidenceBoard items={w.evidence}/><BattleLog items={w.attacks}/></div></>}
    <section id="section-subject" className="panel"><h3>Subject property</h3><div className="fields">
      {property_id && <div><small>Property ID</small><strong>{typeof property_id==="string"?property_id:property_id.value}</strong>{typeof property_id!=="string"&&<TagBadge v={property_id}/>}</div>}
      {Object.entries({...facts,indicated_value:a.indicated_value,tax_rate:a.tax_rate}).map(([k,v])=><div key={k}>
        <small>{k.replaceAll("_"," ")}</small>
        <strong>{k.includes("value")?money(v.value):typeof v.value==="number"&&k==="tax_rate"?v.value.toLocaleString("en-US",{style:"percent",minimumFractionDigits:1,maximumFractionDigits:6}):k==="year_built"?v.value??"—":v.value?.toLocaleString("en-US")??"—"}</strong>
        <TagBadge v={v}/>
      </div>)}
    </div></section>
    <div id="section-comps"><CompTable result={r}/></div>
    <details className="panel"><summary>What we double-checked</summary>{r.verifier_issues.length?r.verifier_issues.map((v,i)=><p key={i}>{v}</p>):<p>No issues reported.</p>}</details>
    <div id="section-protest"><ProtestDoc filing={a.worth_filing} text={p.full_text_markdown}/></div>
    <div className="split"><section className="panel"><h3>Talking points</h3><ul>{p.talking_points.map((t,i)=><li key={i}>{t}</li>)}</ul></section>
      <section className="panel"><h3>How to file</h3>{p.how_to_file.split(/(?<=[.!?])\s+/).map((s,i)=><p key={i} className={/deadline|days|may 15|file by/i.test(s)?"amber":""}>{s}</p>)}</section></div>
    <section className="panel"><h3>Sources</h3>{r.sources.map((s,i)=><p key={i}><Source url={s.url}>{s.title}</Source></p>)}</section>
    <FileItWizard result={r}/>
  </article>
}
