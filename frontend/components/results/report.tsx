"use client";
import {useMemo} from "react";
import type {SledgeResult} from "@/lib/types";
import FileItWizard from "../FileItWizard";
import SavingsHero from "./savings-hero";
import VerdictCard from "./verdict-card";
import EvidenceBoard from "./evidence-board";
import BattleLog from "./battle-log";
import CompTable from "./comp-table";
import ProtestDoc from "./protest-doc";
import {money,TagBadge} from "../ui/tag-badge";

function domainOf(url:string){
  try{return new URL(url).hostname.replace(/^www\./,"")}catch{return "source"}
}

export default function Report({result:r}:{result:SledgeResult}){
  const {war_room:w,protest:p,analysis:a,subject:{address,property_id,...facts}}=r;

  const reduction = useMemo(()=>{
    const prop = typeof a.proposed_value.value==="number"?a.proposed_value.value:null;
    const req = typeof a.requested_value.value==="number"?a.requested_value.value:null;
    return prop!==null&&req!==null&&prop>req?prop-req:null;
  },[a.proposed_value.value,a.requested_value.value]);

  const winBand = w?.verdict
    ? `${w.verdict.win_probability_low}–${w.verdict.win_probability_high}%`
    : a.win_probability_band || "—";

  return <article className="report dash-report">
    <div className="dash-header">
      <div>
        <div className="dash-badges">
          <span className="dash-pill">Travis County Case Dashboard</span>
          <span className={`dash-pill ${a.worth_filing?"dash-pill-green":"dash-pill-muted"}`}>
            {a.worth_filing?"Strong Protest Case":"Fair Valuation"}
          </span>
        </div>
        <h2 className="dash-title">{address}</h2>
      </div>
      <a className="filing-link dash-cta" href="#file-your-protest">Prepare &amp; File Packet →</a>
    </div>

    <div className="dash-kpis">
      <div className="dash-kpi">
        <small>Est. Annual Savings</small>
        <strong className="green">{money(a.est_annual_savings.value)}</strong>
        <span>per year at {typeof a.tax_rate.value==="number"?`${(a.tax_rate.value*100).toFixed(2)}%`:"2.00%"}</span>
      </div>
      <div className="dash-kpi">
        <small>Target Reduction</small>
        <strong>{reduction!==null?money(reduction):"—"}</strong>
        <span>{a.gap_percent!=null?`${a.gap_percent}% below TCAD`:"based on comps"}</span>
      </div>
      <div className="dash-kpi">
        <small>Verified Comps</small>
        <strong>{r.comps.length}</strong>
        <span>median {money(a.median_price_per_sqft.value)}/sqft</span>
      </div>
      <div className="dash-kpi">
        <small>Win Odds</small>
        <strong className="dash-blue">{winBand}</strong>
        <span>{r.sources.length} cited sources</span>
      </div>
    </div>

    <nav className="dash-tabs" aria-label="Dashboard sections">
      <a href="#section-overview">Overview</a>
      {w&&<a href="#section-evidence">Evidence &amp; War Room</a>}
      <a href="#section-comps">Comps ({r.comps.length})</a>
      <a href="#section-protest">Protest Brief</a>
      <a href="#section-sources">Laws &amp; Sources ({r.sources.length})</a>
      <a href="#file-your-protest">File It</a>
    </nav>

    <div id="section-overview"><SavingsHero a={a}/></div>

    {w&&<div id="section-evidence" className="dash-stack">
      <VerdictCard room={w}/>
      <div className="split"><EvidenceBoard items={w.evidence}/><BattleLog items={w.attacks}/></div>
    </div>}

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

    <div id="section-comps"><CompTable result={r}/></div>

    <details className="panel dash-card">
      <summary>Verification Audit ({r.verifier_issues.length?`${r.verifier_issues.length} notes`:"All clear"})</summary>
      <div className="dash-audit-list">
        {r.verifier_issues.length?r.verifier_issues.map((v,i)=><p key={i}>{v}</p>):<p>No discrepancies found against cited pages.</p>}
      </div>
    </details>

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

    <section id="section-sources" className="panel dash-card">
      <div className="dash-card-head"><h3>Cited Laws &amp; Sources</h3><small>{r.sources.length} verified links</small></div>
      <div className="dash-sources">
        {r.sources.map((s,i)=><a key={i} className="dash-source-chip" href={s.url} target="_blank" rel="noreferrer">
          <span className="dash-source-domain">{domainOf(s.url)}</span>
          <strong>{s.title}</strong>
        </a>)}
      </div>
    </section>

    <FileItWizard result={r}/>
  </article>
}
