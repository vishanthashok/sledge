"use client";
import type {AgentEvent} from "@/lib/types";
import type {SledgeResult} from "@/lib/types";
import FileItWizard from "../FileItWizard";
import Overview from "./overview";
import VerdictCard from "./verdict-card";
import EvidenceBoard from "./evidence-board";
import BattleLog from "./battle-log";
import CompTable from "./comp-table";
import ProtestDoc from "./protest-doc";
import {money,TagBadge} from "../ui/tag-badge";

function domainOf(url:string){
  try{return new URL(url).hostname.replace(/^www\./,"")}catch{return "source"}
}


export type Tab="Overview"|"Property"|"Comparable sales"|"War Room"|"Evidence"|"Sources"|"Protest letter"|"Filing desk";
type Props={
  result:SledgeResult;
  tab:Tab;
  go:(tab:Tab)=>void;
  events:AgentEvent[];
  preview:boolean; mock:boolean;
  explore:React.ReactNode;
  open:()=>void;
};

export default function Report({result:r,tab,go,events,preview,mock,explore,open}:Props){
  const {war_room:w,protest:p,analysis:a,subject:{address,property_id,...facts}}=r;
  return <article className="report" aria-label={address} onClick={event=>{
    const link=(event.target as HTMLElement).closest("a");
    const target=link?.getAttribute("href");
    if(target==="#section-subject"||target==="#section-comps"||target==="#section-protest"){
      event.preventDefault();
      go(target==="#section-subject"?"Property":target==="#section-comps"?"Comparable sales":"Protest letter");
    }
  }}>
    {tab==="Overview"&&<Overview result={r} go={go}/>}
    {tab==="Property"&&<>
    <section id="section-subject" className="panel dash-card">
      <div className="dash-card-head"><h3>Subject Property Profile</h3><small>TCAD &amp; public records</small></div>
      <div className="fields">
        {property_id && <div><small>Property ID</small><strong>{typeof property_id==="string"?property_id:property_id.value}</strong>{typeof property_id!=="string"&&<TagBadge v={property_id}/>}</div>}
        {Object.entries({...facts,indicated_value:a.indicated_value,tax_rate:a.tax_rate}).map(([k,v])=><div key={k}>
          <small>{k.replaceAll("_"," ")}</small>
          <strong>{k.includes("value")?money(v.value):typeof v.value==="number"&&k==="tax_rate"?v.value.toLocaleString("en-US",{style:"percent",minimumFractionDigits:1,maximumFractionDigits:6}):k==="year_built"?v.value??"—":v.value?.toLocaleString("en-US")??"—"}</strong>
          <TagBadge v={v}/>
        </div>)}
      </div>
    </section>

    </>}
    {tab==="Comparable sales"&&<div id="section-comps"><CompTable result={r}/></div>}
    <div className="view" hidden={tab!=="Evidence"}>
      {w?<EvidenceBoard items={w.evidence}/>:<section className="panel"><h3>Case evidence</h3><p>Quick review includes comparable sales and verification notes.</p><button onClick={()=>go("Comparable sales")}>See comparable sales</button></section>}
    <details className="panel dash-card">
      <summary>Verification Audit ({r.verifier_issues.length?`${r.verifier_issues.length} notes`:"All clear"})</summary>
      <div className="dash-audit-list">
        {r.verifier_issues.length?r.verifier_issues.map((v,i)=><p key={i}>{v}</p>):<p>No discrepancies found against cited pages.</p>}
      </div>
    </details>

    </div>
    {tab==="War Room"&&<>
      {w?<><VerdictCard room={w}/><BattleLog items={w.attacks}/></>:<section className="panel"><h3>Quick review</h3><p>Start a War Room review to see agent challenges and rebuttals.</p><button onClick={open}>New review</button></section>}
      {!!events.length&&<details className="panel"><summary>Agent activity</summary>{events.map((e,i)=><p key={i}><small>{e.agent} / {e.action}</small>　{e.detail}</p>)}</details>}
      {preview&&explore}
    </>}
    <div className="view documents" hidden={tab!=="Protest letter"}>
    <div id="section-protest">
      <ProtestDoc filing={a.worth_filing} text={p.full_text_markdown} summary={p.summary} grounds={p.grounds}/>
    </div>

    <div className="split">
      <section className="panel dash-card">
        <div className="dash-card-head"><h3>Hearing Playbook</h3><small>{p.talking_points.length} key points</small></div>
        <ol className="dash-steps">
          {p.talking_points.map((t,i)=><li key={i}><span>{i+1}</span><p>{t}</p></li>)}
        </ol>
      </section>
      <section className="panel dash-card">
        <div className="dash-card-head"><h3>Filing Checklist</h3><small>TCAD procedure</small></div>
        <div className="dash-checklist">
          {p.how_to_file.split(/(?<=[.!?])\s+/).filter(Boolean).map((s,i)=><p key={i} className={/deadline|days|may 15|file by/i.test(s)?"dash-deadline-callout":""}>{s}</p>)}
        </div>
      </section>
    </div>

    </div>
    {tab==="Sources"&&<>
    <section id="section-sources" className="panel dash-card">
      <div className="dash-card-head"><h3>Cited Laws &amp; Sources</h3><small>{r.sources.length} links</small></div>
      <div className="dash-sources">
        {r.sources.map((s,i)=><a key={i} className="dash-source-chip" href={s.url} target="_blank" rel="noreferrer">
          <span className="dash-source-domain">{domainOf(s.url)}</span>
          <strong>{s.title}</strong>
        </a>)}
      </div>
    </section>

    </>}
    <div className="view" hidden={tab!=="Filing desk"}>
      {preview&&!mock?<section className="panel"><h3>Sample case</h3><p>Analyze your own property to prepare a filing packet. Sample information cannot be submitted.</p><button className="primary" onClick={open}>Analyze my property</button></section>:<FileItWizard result={r}/>}
    </div>
  </article>
}
