export function LogoMark({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <defs>
        <linearGradient id="krishi-g" x1="4" y1="28" x2="28" y2="4" gradientUnits="userSpaceOnUse">
          <stop stopColor="#0f6b38" />
          <stop offset="1" stopColor="#34c77b" />
        </linearGradient>
      </defs>
      <path d="M16 29V17" stroke="url(#krishi-g)" strokeWidth="3" strokeLinecap="round" />
      <path d="M16 18C16 11 11 6 3 6c0 7.5 5 12 13 12z" fill="url(#krishi-g)" />
      <path d="M16 15c0-6 4-10.5 12-10.5 0 6.5-4.5 10.5-12 10.5z" fill="#34c77b" opacity=".85" />
    </svg>
  );
}

export function Logo({ className = "", hideText = false }: { className?: string; hideText?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-2 text-[1.1875rem] font-semibold tracking-tight text-ink ${className}`}>
      <LogoMark />
      {!hideText && "KrishiOS"}
    </span>
  );
}
