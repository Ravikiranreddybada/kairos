/** Kairos mark: a blue disc with a "K" built from a stem and two forecast strokes,
 *  the upper one dotted into a fan the way a forecast widens into the future. */
export function LogoMark({ size = 44 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true" className="shrink-0">
      <defs>
        <linearGradient id="kairos-mark" x1="8" y1="4" x2="36" y2="42" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#5ab8f2" />
          <stop offset="1" stopColor="#1f7fd0" />
        </linearGradient>
      </defs>
      <circle cx="22" cy="22" r="22" fill="url(#kairos-mark)" />
      <path d="M15.5 12v20" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
      <path d="M16.5 23.5 28.5 32" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
      <path d="M16.5 22.5 25 15" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
      <circle cx="28.6" cy="12.6" r="1.7" fill="#fff" />
      <circle cx="31.4" cy="16.2" r="1.3" fill="#fff" fillOpacity="0.75" />
    </svg>
  );
}
