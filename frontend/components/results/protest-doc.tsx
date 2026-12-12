"use client";
import {useState} from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";

export default function ProtestDoc({
  text,
  filing,
  summary,
  grounds,
}:{
  text:string;
  filing:boolean;
  summary?:string;
  grounds?:string;
}){
  const [label,set]=useState("Copy letter");
  const [view,setView]=useState<"brief"|"letter">("brief");

  async function copy(){
    try{await navigator.clipboard.writeText(text);set("Copied")}
    catch{set("Select letter to copy")}
    setTimeout(()=>set("Copy letter"),2400);
  }

  return <section className="panel dash-card">
    <div className="row tools dash-doc-bar">
      <div>
        <h3>{filing?"Protest Brief & Letter":"Case Review"}</h3>
        <small>Review before submitting to Travis Central Appraisal District</small>
      </div>
      <div className="dash-doc-actions">
        <div className="switch" role="group" aria-label="Document view">
          <button type="button" aria-pressed={view==="brief"} onClick={()=>setView("brief")}>Easy Read</button>
          <button type="button" aria-pressed={view==="letter"} onClick={()=>setView("letter")}>Formal Letter</button>
        </div>
        <button type="button" onClick={copy}>{label}</button>
        <button type="button" onClick={()=>window.print()}>Print / PDF</button>
        <a download="SLEDGE-protest.md" href={'data:text/markdown;charset=utf-8,'+encodeURIComponent(text)}>Download .md</a>
      </div>
    </div>

    {view==="brief"&&(summary||grounds)&&<div className="dash-brief-grid">
      {summary&&<div className="dash-brief-box">
        <small>Executive Summary</small>
        <p>{summary}</p>
      </div>}
      {grounds&&<div className="dash-brief-box">
        <small>Statutory Grounds</small>
        <div className="dash-md-inline"><Markdown remarkPlugins={[gfm]}>{grounds}</Markdown></div>
      </div>}
    </div>}

    <div className={`paper ${view==="brief"?"paper-modern":""}`}>
      <Markdown remarkPlugins={[gfm]}>{text}</Markdown>
    </div>
  </section>
}
