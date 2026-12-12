import {useEffect,useRef,useState} from "react";
import {runSledge} from "./api";
import type {AgentEvent,SledgeRequest,SledgeResult,StreamEvent} from "./types";

export type Progress=Extract<StreamEvent,{type:"progress"}>;
export function useSledgeStream(){
  const ctrl=useRef<AbortController|null>(null);
  const [req,request]=useState<SledgeRequest>();
  const [events,append]=useState<AgentEvent[]>([]);
  const [progress,step]=useState<Progress>();
  const [result,finish]=useState<SledgeResult>();
  const [error,fail]=useState("");
  useEffect(()=>()=>ctrl.current?.abort(),[]);
  function reset(){
    ctrl.current?.abort();
    request(undefined);append([]);step(undefined);finish(undefined);fail("");
    window.scrollTo(0,0);
  }
  function start(input:SledgeRequest){
    reset();request(input);
    const {signal}=ctrl.current=new AbortController();
    let done=false;
    runSledge(input,e=>{
      if(signal.aborted||done)return;
      if(e.type==="agent")append(old=>[...old,e]);
      if(e.type==="progress")step(e);
      if(e.type==="error"){done=true;fail(e.message||"Unable to complete the case.")}
      if(e.type==="result"){
        done=true;
        if(!e.data?.analysis||!e.data.subject||!e.data.protest)fail("Incomplete report received.");
        else finish(e.data);
        window.scrollTo(0,0);
      }
    },signal).catch(()=>{if(!signal.aborted&&!done)fail("Connection interrupted. Please retry.")});
  }
  return {req,events,progress,result,error,start,reset};
}
