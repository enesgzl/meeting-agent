/** Two voices, one above the line and one below it, as on the time line. Large sizes also
 *  show the idea: speech goes in, a finished note comes out. */
export function Logo({ size = 32, detail = size >= 40 }: { size?: number; detail?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden className="shrink-0">
      <path d="M4 22.5V13a9 9 0 0 1 9-9h14.75a9.25 9.25 0 0 1 0 18.5z" fill="#f0a01a" />
      <path d="M44 25.5V35a9 9 0 0 1-9 9H20.25a9.25 9.25 0 0 1 0-18.5z" fill="#1a97a6" />
      {detail && (
        <g stroke="#fff" fill="none" strokeLinecap="round" strokeLinejoin="round">
          <path d="M13.5 11.5v3.5M20 9v8.5M26.5 11.5v3.5" strokeWidth="2.8" />
          <path d="m22 35 4 3.8 7.5-7.8" strokeWidth="3.2" />
        </g>
      )}
    </svg>
  );
}
