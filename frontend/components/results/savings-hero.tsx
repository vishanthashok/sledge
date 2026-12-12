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
  return <section className="saving">
    <small>Est. annual savings</small>
    {a.worth_filing?<><strong>{money(amount)}</strong><TagBadge v={savings}/></>:<p>Your value looks fair. A protest probably isn&apos;t worth it.</p>}
  </section>
}
