"use client";
import {useRef,useState} from "react";
import {MotionConfig} from "framer-motion";
import Image from "next/image";
import {LayoutDashboard,House,Scale,Files,Network,BookOpen,FileText,Send,Plus,Search,X,MapPin,ChevronRight,Play} from "lucide-react";
import Hero from "@/components/Hero";
import Board from "@/components/war-room/board";
import Report, {type Tab} from "@/components/results/report";
import {demoRequest} from "@/lib/demo";
import {USE_MOCK} from "@/lib/api";
import {useSledgeStream} from "@/lib/useSledgeStream";
import type {SledgeRequest,SledgeResult} from "@/lib/types";
import sample from "@/mocks/sample-result.json";

const sections=[
  ["Overview",LayoutDashboard],["Property",House],["Comparable sales",Scale],
  ["Evidence",Files],["War Room",Network],["Sources",BookOpen],
  ["Protest letter",FileText],["Filing desk",Send]
] as const;

export default function Home(){
  const {req,events,progress,result,error,start,reset}=useSledgeStream();
  const [tab,select]=useState<Tab>("Overview");
  const dialog=useRef<HTMLDialogElement>(null);
  const busy=!!req&&!error&&!result;
  const data: SledgeResult=result??(sample as SledgeResult);
  const preview=USE_MOCK||!req;
  const active=busy?"War Room":tab;
  const open=()=>{
    dialog.current?.showModal();
    dialog.current?.querySelector<HTMLInputElement>("[name=address]")?.focus();
  };
  function go(next:Tab){
    select(next);
    window.scrollTo(0,0);
  }
  function run(input:SledgeRequest){
    dialog.current?.close();
    go("Overview");
    start(input);
  }
  return <MotionConfig reducedMotion="user">
    <div className="workspace">
      <div className="rail">
        <button className="logo" aria-label="Sledge overview" onClick={()=>{if(!busy)go("Overview")}}>
          <Image src="/sledge-logo.webp" alt="SLEDGE" width={2048} height={682} priority unoptimized/>
        </button>
        <button className="add" onClick={open}><Plus/>New case</button>
        <div className="sections" role="navigation" aria-label="Case sections">
          {sections.map(([name,Icon],i)=><div key={name}>
            {(i===0||i===2||i===6)&&<small>{i===0?"Workspace":i===2?"Analysis":"Protest"}</small>}
            <button aria-current={active===name?"page":undefined} disabled={busy||!!error}
              onClick={e=>{go(name);e.currentTarget.scrollIntoView({block:"nearest",inline:"nearest"})}}>
              <Icon/>{name}{!busy&&!error&&name==="Comparable sales"&&<b>{data.comps.length}</b>}
            </button>
          </div>)}
        </div>
        <div className="jurisdiction"><MapPin/><div>Travis County<small>Texas · TCAD</small></div></div>
      </div>
      <main className="desk">
        <div className="toolbar">
          <div>Cases <ChevronRight/><strong>{error?"Case interrupted":active}</strong></div>
          <form className="lookup" onSubmit={e=>{
            e.preventDefault();
            const address=String(new FormData(e.currentTarget).get("property")).trim();
            if(address){run({address,mode:"agent"});e.currentTarget.reset()}
          }}>
            <Search/><input name="property" required placeholder="Enter a property address" aria-label="Address for War Room review"/>
            <button aria-label="Start War Room review"><ChevronRight/></button>
          </form>
          {preview&&<small>Sample data</small>}
        </div>
        <div className="canvas">
          {error&&req?<section className="panel failure" role="alert"><h2>Case interrupted</h2><p>{error}</p>
            <div className="row"><button onClick={()=>run(req)}>Retry</button><button onClick={()=>run(demoRequest("1"))}>Run the demo house</button><button onClick={reset}>Back to overview</button></div>
          </section>:busy&&req?<><button className="cancel" onClick={reset}>Cancel review</button><Board {...{req,events,progress}}/></>:<>
            <div className="case-head">
              <div><small>{preview?"Sample case":"Case dashboard"}　/　Travis County</small>
                <h1>{data.subject.address.split(",")[0]}</h1>
                <div className="address">{data.subject.address.split(",").slice(1).join(",").trim()}</div>
              </div>
              {!req?<button className="primary" onClick={()=>run(demoRequest("1"))}><Play/>Run demo case</button>:
                <button className="primary" onClick={()=>go("Filing desk")}>Filing desk <ChevronRight/></button>}
            </div>
            <Report result={data} tab={tab} go={go} events={events} preview={preview} mock={USE_MOCK}
              explore={<button className="replay" onClick={()=>run(demoRequest("1"))}><Play/>Run demo house 1</button>}
              open={open}/>
          </>}
          <footer>Not legal advice. Verify values against your TCAD notice.</footer>
        </div>
      </main>
    </div>
    <dialog ref={dialog} aria-label="Start a property review">
      <button className="close" aria-label="Close" onClick={()=>dialog.current?.close()}><X/></button>
      <Hero onSubmit={run}/>
    </dialog>
  </MotionConfig>
}
