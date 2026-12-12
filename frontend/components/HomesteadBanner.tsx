export default function HomesteadBanner({ note }: { note: string | null }) {
  return (
    <div role="alert" className="flex gap-3 rounded-xl border border-red-300 bg-red-50 px-5 py-4 text-red-900">
      <span aria-hidden className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-red-600 text-sm font-bold text-white">!</span>
      <div>
        <div className="font-semibold">Homestead cap applies</div>
        <p className="mt-0.5 text-sm leading-relaxed">{note || "Your appraised value is limited by the homestead cap. A protest may not lower this year's bill."}</p>
      </div>
    </div>
  );
}
