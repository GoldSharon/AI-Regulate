const paths = {
  bank: <path d="m3 8 9-5 9 5v2H3zM5 19h14M3 22h18M6 12v5m6-5v5m6-5v5"/>,
  chart: <path d="M3 4v16h18M7 16v-4m5 4V8m5 8v-6"/>,
  chat: <path d="M21 12a8 8 0 0 1-8 8H9l-6 2 1.5-5A8 8 0 0 1 3 12V9a6 6 0 0 1 6-6h6a6 6 0 0 1 6 6ZM7.5 9h9m-9 4h6" />,
  menu: <path d="M3 6h18M3 12h18M3 18h12" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  grid: (
    <>
      <rect x="3" y="3" width="7" height="7" rx="1.4" />
      <rect x="14" y="3" width="7" height="7" rx="1.4" />
      <rect x="3" y="14" width="7" height="7" rx="1.4" />
      <rect x="14" y="14" width="7" height="7" rx="1.4" />
    </>
  ),
  book: (
    <>
      <path d="M12 5c-3-2-6-2-9-1v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1Zm0 0v15" />
    </>
  ),
  folder: <path d="M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" />,
  file: (
    <>
      <path d="M5 3h9l5 5v13H5zM14 3v6h5M8 13h8m-8 4h6" />
    </>
  ),
  refresh: (
    <>
      <path d="M20 8a8.5 8.5 0 0 0-14-3L3 8m0-5v5h5m-4 8a8.5 8.5 0 0 0 14 3l3-3m0 5v-5h-5" />
    </>
  ),
  activity: <path d="M2 12h4l3-8 5 16 3-8h5" />,
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m16 16 5 5" />
    </>
  ),
  filter: (
    <>
      <path d="M3 7h10m4 0h4M3 17h3m5 0h10" />
      <circle cx="15" cy="7" r="2.2" />
      <circle cx="8.5" cy="17" r="2.2" />
    </>
  ),
  chevron: <path d="m9 5 7 7-7 7" />,
  down: <path d="m6 9 6 6 6-6" />,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6" />,
  back: <path d="M20 12H5m6-6-6 6 6 6" />,
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 6v6l4 2" />
    </>
  ),
  stack: (
    <>
      <path d="m2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5" />
    </>
  ),
  offline: (
    <>
      <path d="M3 3l18 18M2 9c1.2-1 2.3-1.8 3.6-2.4m3.6-1.3a17 17 0 0 1 12.8 3.6M5 13a11 11 0 0 1 5.2-2.7m4.1.2c1.7.4 3.2 1.2 4.7 2.5m-11 4a6.6 6.6 0 0 1 6.8-.8" />
      <circle cx="12" cy="20" r=".8" />
    </>
  ),
  alert: (
    <>
      <path d="M12 3 2 20h20zM12 9v5m0 2v1" />
    </>
  ),
  lock: (
    <>
      <rect x="4" y="10" width="16" height="11" rx="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v3" />
    </>
  ),
  check: <path d="m4 12 5 5L20 6" />,
  shield: (
    <>
      <path d="M12 2c3 2 6 3 9 3v6c0 5-4 8-9 11-5-3-9-6-9-11V5c3 0 6-1 9-3Z" />
      <path d="m8 12 3 3 5-6" />
    </>
  ),
  branch: (
    <>
      <circle cx="6" cy="5" r="2" />
      <circle cx="6" cy="19" r="2" />
      <circle cx="18" cy="7" r="2" />
      <path d="M6 7v10m0-3c7 0 12-1 12-5" />
    </>
  ),
};

export function Icon({ name, size = 18, className = '' }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      className={`shrink-0 ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name]}
    </svg>
  );
}

export function DossierDrawing() {
  return (
    <svg
      viewBox="0 0 260 228"
      aria-hidden="true"
      className="pointer-events-none h-44 w-52"
    >
      <defs>
        <pattern id="draft-grid" width="19" height="19" patternUnits="userSpaceOnUse">
          <path d="M19 0H0v19" fill="none" stroke="#bad9e8" opacity=".20" strokeWidth=".8" />
        </pattern>
        <g id="sheet" strokeLinejoin="round">
          <path d="m0 0 71-37 26 3 47 36-82 46z" fill="#325a71" stroke="#a5c9d9" />
          <path d="m71-37 10 12 16-9" fill="none" stroke="#b6d6e6" />
        </g>
      </defs>
      <rect x="12" y="10" width="237" height="207" fill="url(#draft-grid)" />
      <g fill="none" stroke="#94b8ca" strokeWidth=".9">
        <path strokeDasharray="3 5" d="m18 154 100 64 128-71M118 219v-34M26 137V71l78-41M188 51l40 22v67" />
        <path d="M13 23h9m-4.5-4.5v9m220 166h9m-4.5-4.5v9" />
      </g>
      <g strokeLinejoin="round">
        <path d="m35 130 88-46 91 50-90 52z" fill="#233f50" stroke="#91bacd" />
        <path d="m35 130 89 52v10l-89-52z" fill="#487387" stroke="#9bbfce" />
        <path d="m124 182 90-48v10l-90 48z" fill="#253e50" stroke="#9bbfce" />
      </g>
      <use href="#sheet" transform="translate(49 120)" />
      <use href="#sheet" transform="translate(48 109)" />
      <use href="#sheet" transform="translate(49 98)" />
      <g transform="matrix(.87,-.455,.72,.54,42,83)" strokeLinejoin="round">
        <path d="M0 0h78l18 18v79H0z" fill="#c9e2ed" stroke="#f2fbff" strokeWidth="1.5" />
        <path d="M78 0v18h18" fill="#95bbd0" stroke="#f2fbff" />
        <path d="M11 13h29v6H11z" fill="#31536b" />
        <path d="M11 29h65m-65 8h50m-50 14h68m-68 8h68m-68 8h42" fill="none" stroke="#51748a" strokeWidth="2" />
        <path d="M11 78h28v6H11z" fill="#df8d56" />
      </g>
      <g fill="none" stroke="#ffac6d">
        <path d="m152 80 26-33h44" strokeWidth="1" />
        <circle cx="152" cy="80" r="2.6" fill="#ffac6d" />
        <path d="M218 43h6v7h-6z" fill="#ffac6d" />
      </g>
      <text x="21" y="207" fill="#d2e5ef" fontFamily="monospace" fontSize="8" letterSpacing="1.4">
        FIG. 01 / SOURCE RECORD
      </text>
    </svg>
  );
}
