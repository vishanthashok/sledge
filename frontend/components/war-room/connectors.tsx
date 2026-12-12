import {useLayoutEffect,useState} from "react";
import {motion} from "framer-motion";
import type {AgentEvent} from "@/lib/types";

export default function Connectors({event}:{event:AgentEvent}){
  const [path,set]=useState("");
  useLayoutEffect(()=>{
    const target=event.agent!=="redteam"?event.agent:/defect|roof|flood|condition/i.test(event.detail)?"defects_hunter":/market|inventory|trend/i.test(event.detail)?"market_hunter":/comp|sale/i.test(event.detail)?"comps_hunter":null;
    if(!target)return;
    function draw(){
      const a=document.getElementById("redteam"),b=document.getElementById(target!);
      if(!a||!b)return;
      const x=a.offsetLeft,y=a.offsetTop+a.offsetHeight/2,r=b.offsetLeft+b.offsetWidth,s=b.offsetTop+b.offsetHeight/2;
      set(x>r?'M'+x+' '+y+'H'+(x+r)/2+'V'+s+'H'+r:'M'+(x+6)+' '+a.offsetTop+'h-12V'+s+'h6');
    }
    draw();window.addEventListener("resize",draw);
    return ()=>window.removeEventListener("resize",draw);
  },[event]);
  return <svg className={'connector '+event.action}><motion.path d={path} initial={{opacity:0}} animate={{opacity:1}} transition={{duration:.25}} stroke="currentColor" fill="none" strokeWidth="2"/></svg>
}
