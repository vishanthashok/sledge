import type {SledgeResult} from "@/lib/types";
import {Source,TagBadge,money} from "../ui/tag-badge";
export default function CompTable({result:r}:{result:SledgeResult}){
  const median=r.analysis.median_price_per_sqft;
  return <section className="panel"><h3>Comparable sales</h3><div className="scroll"><table>
    <thead><tr>{["Address","Price","Sold","Sqft","$/sqft"].map(t=><th key={t}>{t}</th>)}</tr></thead>
    <tbody>{r.comps.map((c,i)=><tr key={i}>
      <td><Source url={c.source_url}>{c.address}</Source> {c.weak&&<small tabIndex={0} title={c.weak_reason??undefined} className="tag amber">Weak</small>}</td>
      <td>{money(c.price.value)} <TagBadge v={c.price}/></td><td>{c.sold_date??"—"}</td><td>{c.sqft?.toLocaleString("en-US")}</td><td>{money(c.price_per_sqft)}</td>
    </tr>)}</tbody>
    <tfoot><tr><td colSpan={4}>Median price per sqft <TagBadge v={median}/></td><td>{money(median.value)}</td></tr></tfoot>
  </table></div></section>
}
