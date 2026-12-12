import {ArrowUpRight,ChevronRight,AlertTriangle,ShieldCheck} from "lucide-react";
import type {SledgeResult,Value} from "@/lib/types";
import {money,TagBadge} from "../ui/tag-badge";
import SavingsHero from "./savings-hero";

type Props={
  result:SledgeResult;
  go:(tab:"War Room"|"Comparable sales"|"Property"|"Evidence"|"Protest letter")=>void;
};
export default function Overview({result:r,go}:Props){
  const {analysis:a,war_room:w,subject:s}=r;
  const v=w?.verdict;
  const facts:[string,Value][]=[["Sq ft",s.sqft],["Beds",s.beds],["Baths",s.baths],["Built",s.year_built]];
  const median=a.median_price_per_sqft;
  const scale=Math.max(...r.comps.map(c=>c.price_per_sqft),Number(median.value)||0,1);
  return <div className="overview">
    <div className="metrics">
      <SavingsHero a={a}/>
      <section><small>Proposed value</small><strong>{money(a.proposed_value.value)}</strong><TagBadge v={a.proposed_value}/></section>
      <section><small>Requested value</small><strong>{money(a.requested_value.value)}</strong><TagBadge v={a.requested_value}/>{a.gap_percent!=null&&<span className="gap-label">{a.gap_percent}% gap</span>}</section>
      <section><small>Reduction odds</small><strong>{v?v.win_probability_low+"–"+v.win_probability_high+"%":a.win_probability_band||"—"}</strong>
        {v?<div className="band"><i style={{left:v.win_probability_low+"%",right:100-v.win_probability_high+"%"}}/></div>:<small>Case assessment</small>}
      </section>
    </div>
    {a.homestead_cap_flag&&<details className="cap" open><summary><AlertTriangle/>Homestead cap may limit savings</summary><p>{a.homestead_cap_note}</p></details>}
    <div className="overview-grid">
      <section className="panel chart">
        <div className="panel-heading"><h3>Comparable sales</h3><button onClick={()=>go("Comparable sales")}>View table <ArrowUpRight/></button></div>
        <div className="legend">Price per square foot <span>Median {money(median.value)}</span></div>
        <div className="plots">
          {r.comps.map(c=><button key={c.address} onClick={()=>go("Comparable sales")} title={c.weak?c.weak_reason||"Weak match":c.address}>
            <span>{c.address.split(",")[0]}</span>
            <span className="track"><i className={c.weak?"weak":""} style={{width:c.price_per_sqft/scale*100+"%"}}/>
              {typeof median.value==="number"&&<b style={{left:median.value/scale*100+"%"}}/>}</span>
            <strong>{money(c.price_per_sqft)}</strong>
          </button>)}
          {!r.comps.length&&<p>No comparable sales returned.</p>}
        </div>
        {r.comps.some(c=>c.weak)&&<div className="weak-key">Weak match</div>}
      </section>
      <section className="panel house-card">
        <div className="panel-heading"><h3>Property profile</h3><button aria-label="Open property profile" onClick={()=>go("Property")}><ArrowUpRight/></button></div>
        <div className="sketch" role="img" aria-label="Illustrative architectural sketch"/>
        <div className="specs">{facts.map(([label,fact])=>
          <div key={String(label)}><small>{String(label)}</small><strong>{(label==="Sq ft"?fact.value?.toLocaleString("en-US"):fact.value)??"—"}</strong></div>)}</div>
      </section>
    </div>
    <section className="panel decision">
      <ShieldCheck/><div><small>{v?"Judge’s verdict":"Case summary"}</small><p>{v?.reasoning||r.protest.summary}</p></div>
      <button onClick={()=>go(v?"War Room":"Protest letter")}>{v?"Review verdict":"Review brief"} <ChevronRight/></button>
    </section>
  </div>
}
