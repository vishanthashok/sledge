import type { SledgeResult } from "@/lib/types";
import SavingsCard from "./SavingsCard";
import HomesteadBanner from "./HomesteadBanner";
import SubjectCard from "./SubjectCard";
import CompTable from "./CompTable";
import ProtestDoc from "./ProtestDoc";
import { HowToFile, SourcesList, TalkingPoints, VerifierList } from "./InfoCards";

export default function Results({ result }: { result: SledgeResult }) {
  const a = result.analysis;
  const p = result.protest;
  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6 sm:py-10">
      <SavingsCard result={result} />
      {a?.homestead_cap_flag && <HomesteadBanner note={a.homestead_cap_note} />}
      <SubjectCard subject={result.subject} />
      <CompTable comps={result.comps} median={a?.median_price_per_sqft} indicated={a?.indicated_value} />
      <VerifierList issues={result.verifier_issues} />
      <ProtestDoc markdown={p?.full_text_markdown ?? ""} address={result.subject?.address ?? ""} />
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <TalkingPoints points={p?.talking_points ?? []} grounds={p?.grounds} />
        <HowToFile text={p?.how_to_file ?? ""} />
      </div>
      <SourcesList sources={result.sources} />
    </div>
  );
}
