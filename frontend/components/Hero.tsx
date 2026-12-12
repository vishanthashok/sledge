import {demoRequest} from "@/lib/demo";
import {useState} from "react";
import {ArrowRight, MapPin, House, Network, Zap, Globe2, ShieldCheck, FileCheck2, Plus} from "lucide-react";
import type {SledgeRequest, Notice} from "@/lib/types";

export default function Hero({onSubmit}:{onSubmit:(r:SledgeRequest)=>void}){
  const [mode,set]=useState<"agent"|"linear">("agent");
  const [rate,change]=useState("2.0");
  function submit(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();
    const data=new FormData(e.currentTarget);
    const address=String(data.get("address")).trim();
    const notice:Notice={};
    data.forEach((v,k)=>{
      if(!v||k==="address")return;
      if(k==="homestead")notice.homestead=v==="yes";
      else Object.assign(notice,{[k]:Number(v)});
    });
    onSubmit({address,mode,notice:Object.keys(notice).length?notice:undefined,tax_rate:rate&&Number(rate)!==2?Number(rate)/100:undefined});
  }
  return <section className="landing">
    <div className="blueprint" aria-hidden="true"/>
    <div className="intro">
      <div className="eyebrow">Travis County <span>/</span> Texas</div>
      <h1>Your appraisal is<br/>probably wrong.<br/><em>SLEDGE it.</em></h1>
      <p>Travis County property tax protests, built by an AI war room.</p>
      <form onSubmit={submit}>
        <div className="switch">{(["linear","agent"] as const).map(m=><button key={m} type="button" aria-pressed={m===mode} onClick={()=>set(m)}>{m==="agent"?<><Network/> War Room</>:<><Zap/> Quick</>}</button>)}</div>
        <div className="search"><MapPin/><input name="address" aria-label="Property address" placeholder="Enter your home address" required pattern=".*\S.*" autoComplete="street-address"/><button className="primary">SLEDGE IT <ArrowRight/></button></div>
        <details><summary><Plus/> Have your appraisal notice?</summary>
          <div className="fields">{["proposed_market_value","proposed_appraised_value","last_year_appraised_value","sqft","year_built","beds","baths"].map(k=><label key={k}>{k.replaceAll("_"," ")}<input name={k} type="number" min="0" step={k==="baths"?0.5:1}/></label>)}
          <label>Homestead<select name="homestead"><option value="">Unknown</option><option value="yes">Yes</option><option value="no">No</option></select></label>
          <label>Tax rate % <small className="amber">{Number(rate)===2?"ASSUMED":""}</small><input value={rate} onChange={e=>change(e.target.value)} type="number" step="any" min="0" max="100"/></label></div>
        </details>
      </form>
      <div className="row demos">Try a case {(["1","2"] as const).map(d=><button key={d} onClick={()=>onSubmit(demoRequest(d))}><House/> Demo house {d}</button>)}</div>
    </div>
    <div className="strip"><span><Globe2/> Live web evidence.</span><span><ShieldCheck/> Adversarial review.</span><span><FileCheck2/> Every number cited.</span></div>
  </section>
}
