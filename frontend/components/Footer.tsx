import Logo from "./Logo";

export default function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-steel-50">
      <div className="mx-auto flex max-w-5xl flex-col gap-2 px-5 py-6 text-sm text-slate-600 sm:flex-row sm:items-center sm:justify-between">
        <p className="font-medium text-navy">Not legal advice. Verify values against your TCAD notice.</p>
        <div className="flex items-center gap-3 text-xs text-slate-500"><Logo className="text-[18px] text-navy" /><span>Built at Claude Community x Tavily Build Day</span></div>
      </div>
    </footer>
  );
}
