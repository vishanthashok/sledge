export default function ErrorState({ message, onRetry, onDemo, onReset }: {
  message: string; onRetry: () => void; onDemo: () => void; onReset: () => void;
}) {
  return (
    <div className="mx-auto max-w-xl px-5 py-16 sm:py-24">
      <div className="rounded-2xl border border-slate-200 bg-white p-7 shadow-sm sm:p-9">
        <div className="flex h-11 w-11 items-center justify-center rounded-full bg-red-50 text-xl font-bold text-red-600 ring-1 ring-red-200">!</div>
        <h2 className="mt-5 font-serif text-2xl font-semibold text-navy">We hit a snag.</h2>
        <p className="mt-2 text-slate-600">Something went wrong while building your protest. Your data is safe. Try again, or see how SLEDGE works with a demo house.</p>
        {message && <p className="mt-4 rounded-md bg-slate-50 px-4 py-3 font-mono text-xs text-slate-600">{message}</p>}
        <div className="mt-6 flex flex-wrap gap-3">
          <button onClick={onRetry} className="rounded-md bg-navy px-5 py-2.5 font-semibold text-white hover:bg-navy-800">Retry</button>
          <button onClick={onDemo} className="rounded-md border border-steel px-5 py-2.5 font-semibold text-steel hover:bg-steel-50">Try the demo house</button>
          <button onClick={onReset} className="px-3 py-2.5 text-sm font-medium text-slate-500 hover:text-navy">New address</button>
        </div>
      </div>
    </div>
  );
}
