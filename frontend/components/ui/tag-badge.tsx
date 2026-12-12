import type {Value} from "@/lib/types";
export function money(n:Value["value"]){
  return typeof n==="number"?n.toLocaleString("en-US",{style:"currency",currency:"USD",minimumFractionDigits:Number.isInteger(n)?0:2}):n??"—";
}
export function Source({url,children}:{url?:string|null;children?:React.ReactNode}){
  if(!url||!/^https?:\/\//i.test(url))return <>{children}</>;
  return <a target="_blank" rel="noopener noreferrer" href={url}>{children??url.split("/")[2]} ↗</a>
}
export function TagBadge({v}:{v:Value}){
  const note=v.tag==="NOT_FOUND"?"Enter from your notice":v.formula??v.note??undefined;
  const badge=<small tabIndex={0} className={'tag '+v.tag} title={note}>{v.tag}{v.tag==="NOT_FOUND"&&" · Enter from your notice"}</small>;
  return v.tag==="SOURCED"?<Source url={v.source_url}>{badge}</Source>:badge
}
