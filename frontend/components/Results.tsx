import type { SledgeResult } from "@/lib/types";
import SavingsCard from "./SavingsCard";
import HomesteadBanner from "./HomesteadBanner";
import SubjectCard from "./SubjectCard";
import CompTable from "./CompTable";
import ProtestDoc from "./ProtestDoc";
import { HowToFile, SourcesList, TalkingPoints, VerifierList } from "./InfoCards";
import FileItWizard from "./FileItWizard";

export default function Results({ result }: { result: SledgeResult }) {
  const a = result.analysis;
  const p = result.protest;
  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6 sm:py-10">
      <SavingsCard result={result} />
      {a?.homestead_cap_flag && <HomesteadBanner note={a.homestead_cap_note} />}
      <div id="section-subject">
        <SubjectCard subject={result.subject} />
      </div>
      <div id="section-comps">
        <CompTable comps={result.comps} median={a?.median_price_per_sqft} indicated={a?.indicated_value} />
      </div>
      <VerifierList issues={result.verifier_issues} />
      <div id="section-protest">
        <ProtestDoc markdown={p?.full_text_markdown ?? ""} address={result.subject?.address ?? ""} />
      </div>
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <TalkingPoints points={p?.talking_points ?? []} grounds={p?.grounds} />
        <HowToFile text={p?.how_to_file ?? ""} />
      </div>
      <SourcesList sources={result.sources} />
      <FileItWizard result={result} />
    </div>
  );
}
