import {useEffect,useState} from "react";
import {animate,useReducedMotion} from "framer-motion";
import type {SledgeResult} from "@/lib/types";
import {money,TagBadge} from "../ui/tag-badge";
export default function SavingsHero({a}:{a:SledgeResult["analysis"]}){
  const savings=a.est_annual_savings;
  const [amount,set]=useState(savings.value);
  const reduce=useReducedMotion();
  useEffect(()=>{
    if(reduce||typeof savings.value!=="number")return;
    const animation=animate(0,savings.value,{duration:.29,onUpdate:v=>set(Math.round(v)),onComplete:()=>set(savings.value)});
    return ()=>animation.stop();
  },[reduce,savings.value]);
  return <section className="panel">
    <div className="split">
      <div>{a.worth_filing?<><small>Estimated savings</small><div className="amount">{money(amount)} <span>/ year</span></div><TagBadge v={savings}/></>:<h2>Your value looks fair. A protest probably isn&apos;t worth it.</h2>}</div>
      <div><div className="split values">{[a.proposed_value,a.requested_value].map((v,i)=><div key={i}><small>{i?"Requested":"Proposed"}</small><strong>{money(v.value)}</strong><TagBadge v={v}/></div>)}</div>
        {a.gap_percent!=null&&<><div className="band gap"><i style={{width:a.gap_percent+"%"}}/></div> {a.gap_percent}% gap</>}
      </div>
    </div>
    {a.homestead_cap_flag&&<aside><strong>Homestead cap</strong>　{a.homestead_cap_note}</aside>}
  </section>
}
