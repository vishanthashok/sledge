"use client";
import {demoRequest} from "@/lib/demo";
import {MotionConfig} from "framer-motion";
import Image from "next/image";
import {RotateCcw} from "lucide-react";
import Hero from "@/components/Hero";
import Board from "@/components/war-room/board";
import Results from "@/components/results/report";
import {USE_MOCK} from "@/lib/api";
import {useSledgeStream} from "@/lib/useSledgeStream";

export default function Home(){
  const {req,events,progress,result,error,start,reset}=useSledgeStream();
  return <MotionConfig reducedMotion="user">
    <header><nav><button className="logo" onClick={reset}><Image src="/sledge-logo.webp" alt="SLEDGE" width={2048} height={682} priority unoptimized/></button>
      <div className="row">{USE_MOCK&&<small className="amber">Simulated data</small>}{req?<button onClick={reset}><RotateCcw/> New address</button>:<small className="county">PROPERTY TAX PROTESTS</small>}</div>
    </nav></header>
    <main>{!req?<Hero onSubmit={start}/>:error?<section className="panel failure" role="alert"><h2>Case interrupted</h2><p>{error}</p><div className="row"><button onClick={()=>start(req)}>Retry</button><button className="primary" onClick={()=>start(demoRequest("1"))}>Run the demo house</button></div></section>:result?<Results result={result}/>:<Board {...{req,events,progress}}/>}</main>
    <footer>Not legal advice. Verify values against your TCAD notice.</footer>
  </MotionConfig>
}
