/** SLEDGE logo: house + sledgehammer mark with slab-serif wordmark. Ink follows currentColor. */
export function LogoMark({ className = "", head = "#4F6D96" }: { className?: string; head?: string }) {
  return (
    <svg viewBox="30 135 505 420" className={className} aria-hidden="true">
      <polygon fill="currentColor" points="40,370 293,147 385,229 385,173 445,173 445,282 525,349 525,374 475,374 293,213 115,370" />
      <g fill="currentColor">
        <rect x="205" y="317" width="37" height="36" /><rect x="248" y="317" width="37" height="36" />
        <rect x="205" y="359" width="37" height="35" /><rect x="248" y="359" width="37" height="35" />
      </g>
      <line x1="105" y1="525" x2="335" y2="418" stroke="currentColor" strokeWidth="34" strokeLinecap="round" />
      <polygon fill={head} stroke={head} strokeWidth="18" strokeLinejoin="round" points="314,345 372,321 447,463 389,494" />
    </svg>
  );
}

export default function Logo({ className = "", head }: { className?: string; head?: string }) {
  return (
    <span className={`inline-flex items-end gap-[0.18em] leading-none ${className}`} aria-label="SLEDGE">
      <LogoMark className="h-[1.35em] w-auto shrink-0" head={head} />
      <span className="font-logo tracking-[0.02em]" style={{ lineHeight: 0.8 }}>SLEDGE</span>
    </span>
  );
}
