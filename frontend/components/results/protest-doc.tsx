import {useState} from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
export default function ProtestDoc({text,filing}:{text:string;filing:boolean}){
  const [label,set]=useState("Copy");
  async function copy(){
    try{await navigator.clipboard.writeText(text);set("Copied")}
    catch{set("Select letter to copy manually")}
    setTimeout(()=>set("Copy"),2400);
  }
  return <section>
    <div className="row tools"><h3>{filing?"Protest letter":"Case review"}</h3><button onClick={copy}>{label}</button><button onClick={()=>window.print()}>Print / Save PDF</button><a download="SLEDGE-protest.md" href={'data:text/markdown;charset=utf-8,'+encodeURIComponent(text)}>Download .md</a></div>
    <div className="paper"><Markdown remarkPlugins={[gfm]}>{text}</Markdown></div>
  </section>
}
