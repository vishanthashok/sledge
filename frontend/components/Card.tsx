export default function Card({ title, eyebrow, children, className = "", actions }: {
  title?: React.ReactNode; eyebrow?: string; children: React.ReactNode; className?: string; actions?: React.ReactNode;
}) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-end justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
          <div>
            {eyebrow && <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-steel">{eyebrow}</div>}
            {title && <h2 className="font-serif text-xl font-semibold text-navy">{title}</h2>}
          </div>
          {actions}
        </header>
      )}
      <div className="px-5 py-5 sm:px-6">{children}</div>
    </section>
  );
}
